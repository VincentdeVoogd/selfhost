# selfhost

[![CI/CD](https://github.com/VincentdeVoogd/selfhost/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/VincentdeVoogd/selfhost/actions/workflows/ci-cd.yml)

Mijn self-hosted setup voor het vak DevOps (AP Hogeschool Antwerpen): 13 Docker-containers op een laptop thuis, publiek bereikbaar via HTTPS op `vincent.devoogd.be` via een VPS en een WireGuard-tunnel.

De volledige uitleg per dienst (doel, motivatie, technische keuzes) en de beveiliging staat op de infopagina: **<https://info.vincent.devoogd.be>**. Deze README is de korte versie voor wie de repo opent.

## Bekijken (voor de lectoren)

- **Startpunt:** <https://info.vincent.devoogd.be> – documentatie van de setup, met links naar alle diensten.
- **Publiek (zonder login):** <https://home.vincent.devoogd.be>, <https://robot.vincent.devoogd.be>, <https://recepten.vincent.devoogd.be/g/home>, <https://status.vincent.devoogd.be/status/selfhost>.
- **Met login:** <https://beheer.vincent.devoogd.be> (beheerdashboard), <https://traefik.vincent.devoogd.be>, <https://backup.vincent.devoogd.be>, <https://recepten.vincent.devoogd.be>, <https://status.vincent.devoogd.be>.
- **Gebruikersnaam en wachtwoord** staan in `LOGIN.md` in de ingediende tar, niet in Git (alles in Git blijft in de geschiedenis staan). Het account `lector` zit in de groep `admins` en ziet dus alles. Het heeft bewust geen tweede factor nodig; zie de infopagina onder Authelia.

## Diensten

| Subdomein | Dienst | Toegang |
|---|---|---|
| `home.` | Homepage: publieke startpagina | publiek |
| `info.` | nginx: infopagina over de setup | publiek |
| `robot.` | Robot-programmeertool (eigen Flask-app) | publiek |
| `recepten.` | Mealie + PostgreSQL | recepten publiek op `/g/home`, beheer met login |
| `status.` | Uptime Kuma | statuspagina publiek, beheer met login |
| `beheer.` | Homepage: beheerdashboard | login |
| `traefik.` | Traefik-dashboard | login, groep `admins` |
| `auth.` | Authelia: single sign-on (forwardAuth + OIDC) | loginportaal |
| `backup.` | Backrest: versleutelde backups (lokaal + Azure) | login, groep `admins` |
| – | socket-proxy, Redis, PostgreSQL, backup-dump | enkel intern |

Het kale domein stuurt door naar `info.`. Beheerders loggen in met wachtwoord en TOTP.

## Architectuur

```
Bezoeker ──HTTPS──▶ VPS (Azure, HAProxy in TCP-modus, PROXY protocol)
                       │ WireGuard-tunnel
                       ▼
                    Laptop thuis: Traefik ──▶ Authelia (forwardAuth)
                                     │
                                     └──▶ containers op het netwerk "proxy"
                                          ├─ Mealie ──▶ PostgreSQL (intern netwerk)
                                          ├─ Authelia ──▶ Redis (intern netwerk)
                                          └─ Traefik / beheer-Homepage ──▶ socket-proxy (intern, read-only)
```

TLS eindigt pas op de laptop (Let's Encrypt via Traefik), dus de VPS kan het verkeer niet lezen.

## Structuur van de repo

```
docker-compose.yml        alle diensten, netwerken en volumes
.env.example              welke variabelen er in .env moeten (.env zelf staat niet in Git)
traefik/dynamic/          middlewares (Authelia, security headers, rate limit) en TLS-opties
authelia/                 configuratie + scripts die de secrets aanmaken (secrets/ staat niet in Git)
homepage/config/          beheerdashboard (beheer.)
homepage/publiek/         publieke startpagina (home.)
site/                     de infopagina (HTML, CSS, nginx-config)
robot/                    eigen Flask-app (Dockerfile, uv.lock)
backup/                   dump-container: nachtelijke pg_dump en SQLite-backups
mealie-seed/              recepten als code + afbeeldingen, gezet via de API van Mealie
tools/                    generator voor de receptafbeeldingen
vps/, laptop/             WireGuard- en HAProxy-configuratie (zonder private sleutels)
.github/workflows/        CI/CD-pipeline
```

## Lokaal of op een nieuwe server opstarten

Vereisten: Docker Engine met de Compose-plugin, en poort 80 en 443 vrij.

```bash
git clone git@github.com:VincentdeVoogd/selfhost.git
cd selfhost
cp .env.example .env              # DOMAIN, ACME_EMAIL, MEALIE_DB_PASSWORD invullen
./authelia/maak-secrets.sh        # secrets + eerste gebruiker (Windows: maak-secrets.ps1)
docker compose up -d --build
docker compose ps                 # alles moet "healthy" zijn
```

Daarna:

1. Log in via `auth.` en registreer een tweede factor. De bevestigingscode staat in de container: `docker compose exec authelia cat /data/notification.txt`.
2. Maak in Mealie een API-token aan, zet het als `MEALIE_API_KEY` in `.env` en zet de recepten erin met `docker compose --profile seed run --rm mealie-seed`.
3. Maak in Uptime Kuma de monitors en een statuspagina met de slug `selfhost` aan.

Lokaal testen kan met `DOMAIN=localtest.me`. Voor de login van Authelia heb je dan wel een vertrouwd certificaat nodig (mkcert). Zie de infopagina voor de details.

## CI/CD

Bij elke push en pull request draait **test** op een runner van GitHub: de compose-configuratie en de Authelia-configuratie valideren, de images bouwen en een smoketest van de robot-app uitvoeren. Zo kan een fout in de loginconfiguratie nooit uitgerold worden.

Na een geslaagde test op `main` draait **deploy** op een self-hosted runner op de server, als aparte gebruiker `deploy`. Die job zet `/opt/selfhost` op de geteste commit, voert `docker compose up -d --build --wait` uit, draait de recepten-seed en ruimt oude images op. Pull requests komen nooit op de self-hosted runner.

Een recept toevoegen = het in `mealie-seed/extra.py` zetten, eventueel met een afbeelding in `mealie-seed/afbeeldingen/`, en pushen.

## Beveiliging in het kort

- Standaard `deny` in Authelia: enkel wat bewust publiek is, is zonder login bereikbaar.
- Geen enkele container behalve Traefik publiceert poorten. Databases en Redis zitten op interne netwerken.
- Traefik en de beheer-Homepage lezen Docker via een read-only socket-proxy, nooit via de echte socket.
- Elke container heeft `no-new-privileges`, een `mem_limit` en een `pids_limit`.
- TLS 1.2+, `sniStrict`, HSTS en security headers (A+ op SSL Labs en securityheaders.com).
- VPS: SSH enkel met sleutel, geen root-login, fail2ban. Laptop: `ufw` laat via de tunnel enkel 80/443 binnen.
- Secrets staan in `.env` en `authelia/secrets/`, nooit in Git.

## Backups

Om 02:30 maakt `backup-dump` consistente dumps van de databases (`pg_dump` voor Mealie, `sqlite3 .backup` voor Uptime Kuma en Authelia). Om 03:00 neemt Backrest (restic) die dumps, `mealie-data`, `.env` en `authelia/secrets/` mee in een versleutelde backup naar een lokale map (`/srv/backups/selfhost`) en naar Azure Blob Storage (offsite). Bewaard worden 7 dagelijkse, 4 wekelijkse en 6 maandelijkse snapshots. Na elke geslaagde backup meldt Backrest zich bij een push-monitor in Uptime Kuma. De workflow **Restore-test** zet een teruggezette dump in een tijdelijke database en controleert hem tegen zijn eigen gegevens (`mealie.meta`: SHA-256-checksum en aantal recepten bij het maken), zonder de live database aan te raken. Hoe je terugzet, staat op de infopagina.

## Secrets

Geen enkel secret staat in Git (`.gitignore`: `.env`, `authelia/secrets/`, private sleutels). **In de ingediende zip zitten wel de echte `.env` en `authelia/secrets/` van de server** (de zip is gemaakt van de deploymap `/opt/selfhost`); in Git en op GitHub staan ze niet. Gewone omgevingsvariabelen staan met uitleg in [`.env.example`](.env.example). Dit zijn de secrets, waar ze staan en hoe je ze aanmaakt:

| Secret | Waar | Hoe aanmaken |
|---|---|---|
| `MEALIE_DB_PASSWORD` | `.env` | zelf kiezen, bv. `openssl rand -base64 24` |
| `MEALIE_API_KEY` | `.env` | in Mealie: Profiel → API Tokens (na de eerste login) |
| `MEALIE_OIDC_CLIENT_SECRET` | `.env` (+ pbkdf2-hash in `authelia/secrets/oidc_mealie_secret.digest`) | `authelia/maak-secrets.sh` |
| `AUTHELIA_REDIS_PASSWORD` | `.env` + `authelia/secrets/redis_password` | `authelia/maak-secrets.sh` |
| sessie-, opslag-, JWT- en HMAC-secret | `authelia/secrets/` | `authelia/maak-secrets.sh` |
| RSA-sleutel voor OIDC-tokens | `authelia/secrets/oidc_jwks.key` | `authelia/maak-secrets.sh` |
| gebruikers + argon2id-hashes | `authelia/secrets/users_database.yml` | `authelia/maak-secrets.sh` (eerste gebruiker), extra gebruikers zie hieronder |
| WireGuard-private sleutels | `/etc/wireguard/vps.key` en `/etc/wireguard/laptop.key` (op de machines zelf) | `wg genkey` |
| SSH-sleutel van de VPS | enkel op mijn pc | aangemaakt door Azure bij het maken van de VM |
| deploy key (enkel lezen) | `/home/deploy/.ssh/selfhost_deploy` op de server | `ssh-keygen -t ed25519`, publieke sleutel in GitHub → Deploy keys |
| Azure Storage account key | enkel in Backrest (env-var `AZURE_ACCOUNT_KEY` van de repository `azure`) | Azure-portal → opslagaccount → Access keys |
| wachtwoord van de restic-repositories | Backrest + mijn wachtwoordmanager | zelf kiezen bij het aanmaken van de repository |
| push-tokens van Uptime Kuma | hooks in Backrest | aangemaakt door Uptime Kuma bij een push-monitor |

Alle secrets op de server zitten versleuteld in de backup (restic).

## Manuele stappen

Alles in Docker wordt door Git en de pipeline beheerd. Deze stappen gebeuren eenmalig met de hand:

**Infrastructuur**
1. **DNS:** A-records `vincent` en `*.vincent` van `devoogd.be` naar het IP van de VPS (68.210.96.43).
2. **Azure-VPS** (Ubuntu 24.04): NSG met enkel 22/tcp, 80/tcp, 443/tcp en 51820/udp open.
3. **WireGuard:** sleutels maken met `wg genkey | tee x.key | wg pubkey`, `vps/wg0.conf` en `laptop/wg0.conf` naar `/etc/wireguard/wg0.conf` kopiëren, de publieke sleutels invullen, `systemctl enable --now wg-quick@wg0` op beide machines.
4. **HAProxy** op de VPS: `apt install haproxy`, `vps/haproxy.cfg` naar `/etc/haproxy/haproxy.cfg`, `systemctl restart haproxy`.
5. **VPS harden:** `PermitRootLogin no` in `/etc/ssh/sshd_config.d/99-hardening.conf`; `fail2ban` met een `jail.local` voor sshd (5 pogingen / 10 min, 1 uur ban, oplopend).
6. **Firewall op de laptop (ufw):** standaard inkomend weigeren; SSH enkel vanaf het thuisnetwerk; op `wg0` enkel 80 en 443.

**Server en pipeline** (details op de infopagina, sectie *Server eenmalig klaarzetten*)
7. Gebruiker `deploy` (geen sudo, groep `docker`), `/opt/selfhost` van `deploy`, deploy key, repo clonen.
8. `.env` invullen en `./authelia/maak-secrets.sh` uitvoeren.
9. Self-hosted runner installeren als `deploy` met label `selfhost`, als service; repo-variabele `DEPLOY_ENABLED=true`.
10. `docker compose up -d --build` (daarna doet de pipeline dit bij elke push).

**Eerste configuratie in de diensten** (zit daarna in de volumes en dus in de backup)
11. **Authelia:** bij de eerste login een tweede factor (TOTP) registreren; de bevestigingscode staat in `docker compose exec authelia cat /data/notification.txt`.
12. **Mealie:** inloggen via Authelia; standaardaccount `changeme@example.com` verwijderen; API-token aanmaken, in `.env` zetten (`MEALIE_API_KEY`) en `docker compose up -d`; de pipeline zet de recepten erin. Groep en huishouden niet privé, zodat `/g/home` publiek is.
13. **Uptime Kuma:** beheerdersaccount, HTTP-monitors (interne URL's met `http://`, zie infopagina), statuspagina met slug `selfhost`, eigen login uit (Authelia staat ervoor), twee push-monitors `Backup lokaal` en `Backup Azure` met interval 90000 s. Optioneel eigen CSS voor de statuspagina.
14. **Azure Storage:** opslagaccount (Standard, LRS, Hot, geen anonieme toegang) met een privé-container `selfhost-backup`.
15. **Backrest:** instance-ID `selfhost`, eigen login uit; repositories `lokaal` (`/lokaal/restic`) en `azure` (`azure:selfhost-backup:/` met `AZURE_ACCOUNT_NAME` en `AZURE_ACCOUNT_KEY`); plannen `nachtelijk-lokaal` (03:00) en `nachtelijk-azure` (03:30) op `/bron`, retentie 7/4/6; per plan een hook `CONDITION_SNAPSHOT_SUCCESS` met `wget -q -O /dev/null "http://uptime-kuma:3001/api/push/<token>?status=up&msg=OK"`.

**Een extra gebruiker toevoegen** (bv. het lectoraccount)
```bash
cd /opt/selfhost
read -rs -p "Wachtwoord: " PW; echo
HASH=$(docker run --rm authelia/authelia:4.39.28 authelia crypto hash generate argon2 --password "$PW" | grep -o '\$argon2id\$[^ ]*'); unset PW
sudo -u deploy nano authelia/secrets/users_database.yml   # blok toevoegen, password: "<HASH>", groups: [admins]
sudo -u deploy docker compose restart authelia
```

**Restore-test:** in Backrest `/bron/dumps` uit een snapshot terugzetten naar `/lokaal/restore-test`, daarna in GitHub *Actions → Restore-test → Run workflow*.

