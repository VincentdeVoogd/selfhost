#!/bin/sh
# Maakt bij het starten en daarna elke nacht om $DUMP_TIJD dumps in /dumps:
#   mealie.dump      PostgreSQL (pg_dump, custom formaat; terugzetten met pg_restore)
#   uptime-kuma.db   SQLite (.backup is veilig terwijl Uptime Kuma draait)
#   authelia.db      SQLite (2FA-registraties)
# Backrest neemt die map daarna mee in de versleutelde backup.
set -u
DUMP_TIJD="${DUMP_TIJD:-02:30}"

log() { echo "$(date '+%F %T') $*"; }

dump() {
  tmp=/dumps/.bezig
  rm -rf "$tmp" && mkdir -p "$tmp" || return 1
  PGPASSWORD="$MEALIE_DB_PASSWORD" pg_dump -h mealie-db -U mealie -d mealie -Fc -f "$tmp/mealie.dump" || return 1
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
