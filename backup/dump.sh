#!/bin/sh
# Maakt bij het starten en daarna elke nacht om $DUMP_TIJD dumps in /dumps:
#   mealie.dump      PostgreSQL (pg_dump, custom formaat; terugzetten met pg_restore)
#   mealie.meta      wanneer gemaakt, aantal recepten, SHA-256 van mealie.dump
#   uptime-kuma.db   SQLite (.backup is veilig terwijl Uptime Kuma draait)
#   authelia.db      SQLite (2FA-registraties)
# Backrest neemt die map daarna mee in de versleutelde backup.
set -u
DUMP_TIJD="${DUMP_TIJD:-02:30}"

log() { echo "$(date '+%F %T') $*"; }

dump() {
  tmp=/dumps/.bezig
  rm -rf "$tmp" && mkdir -p "$tmp" || return 1
  # Mealie dumpen en vastleggen wat er in de dump hoort te zitten (mealie.meta).
  # De restore-test vergelijkt daarmee, en niet met de live database: die kan
  # zelf net het probleem zijn. Wordt er tijdens de dump een recept toegevoegd
  # (telling ervoor en erna verschilt), dan wordt de dump opnieuw gemaakt.
  export PGPASSWORD="$MEALIE_DB_PASSWORD"
  for poging in 1 2 3; do
    voor=$(psql -h mealie-db -U mealie -d mealie -tAc "select count(*) from recipes") || return 1
    pg_dump -h mealie-db -U mealie -d mealie -Fc -f "$tmp/mealie.dump" || return 1
    na=$(psql -h mealie-db -U mealie -d mealie -tAc "select count(*) from recipes") || return 1
    [ "$voor" = "$na" ] && break
    log "aantal recepten veranderde tijdens de dump ($voor -> $na), opnieuw"
  done
  [ "$voor" = "$na" ] || return 1
  {
    echo "GEMAAKT=$(date '+%F %T')"
    echo "RECEPTEN=$na"
    echo "SHA256=$(sha256sum "$tmp/mealie.dump" | cut -d' ' -f1)"
  } > "$tmp/mealie.meta"
  sqlite3 /bron/uptime-kuma/kuma.db ".backup '$tmp/uptime-kuma.db'" || return 1
  sqlite3 /bron/authelia/db.sqlite3 ".backup '$tmp/authelia.db'" || return 1
  # Pas als alles gelukt is de vorige dumps vervangen:
  # een halve dump komt nooit in de backup terecht.
  mv "$tmp"/* /dumps/ && rmdir "$tmp" || return 1
  date '+%F %T' > /dumps/LAATSTE_DUMP
}

seconden_tot_volgende() {
  nu=$(date +%s)
  doel=$(date -d "$(date +%Y-%m-%d) $DUMP_TIJD" +%s)
  [ "$doel" -le "$nu" ] && doel=$((doel + 86400))
  echo $((doel - nu))
}

while true; do
  if dump; then log "dumps gemaakt"; else log "FOUT: dump mislukt (healthcheck wordt rood)"; fi
  wacht=$(seconden_tot_volgende)
  log "volgende dump om $DUMP_TIJD (over ${wacht}s)"
  sleep "$wacht"
done
