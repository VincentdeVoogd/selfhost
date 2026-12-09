# selfhost

[![CI/CD](https://github.com/VincentdeVoogd/selfhost/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/VincentdeVoogd/selfhost/actions/workflows/ci-cd.yml)

Mijn self-hosted setup voor het vak DevOps (AP Hogeschool Antwerpen): 13 Docker-containers op een laptop thuis, publiek bereikbaar via HTTPS op `vincent.devoogd.be` via een VPS en een WireGuard-tunnel.

De volledige uitleg per dienst (doel, motivatie, technische keuzes) en de beveiliging staat op de infopagina: **<https://info.vincent.devoogd.be>**. Deze README is de korte versie voor wie de repo opent.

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
