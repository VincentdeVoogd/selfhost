#!/usr/bin/env bash
# Maakt de secrets en de eerste gebruiker voor Authelia aan in authelia/secrets/.
# Bestaande bestanden worden NIET overschreven, dus je kan dit veilig opnieuw draaien
# (bv. na een update die nieuwe secrets nodig heeft).  Gebruik: ./authelia/maak-secrets.sh
set -euo pipefail
AUTHELIA_IMAGE="authelia/authelia:4.39.28"
dir="$(cd "$(dirname "$0")" && pwd)/secrets"
envfile="$(cd "$(dirname "$0")/.." && pwd)/.env"
mkdir -p "$dir" && chmod 700 "$dir"

willekeurig() { head -c 96 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 64; }

for naam in session_secret storage_encryption_key jwt_secret oidc_hmac_secret; do
  if [[ -f "$dir/$naam" ]]; then echo "Bestaat al: $naam"; continue; fi
  willekeurig > "$dir/$naam"; chmod 600 "$dir/$naam"; echo "Aangemaakt: $naam"
done

# RSA-sleutel waarmee Authelia de OIDC-tokens ondertekent
if [[ -f "$dir/oidc_jwks.key" ]]; then echo "Bestaat al: oidc_jwks.key"; else
  openssl genrsa -out "$dir/oidc_jwks.key" 2048 2>/dev/null
  chmod 600 "$dir/oidc_jwks.key"; echo "Aangemaakt: oidc_jwks.key"
fi

# Client secret voor Mealie: platte tekst in .env (voor Mealie), hash voor Authelia
if [[ -f "$envfile" ]]; then
  plain="$(grep -E '^MEALIE_OIDC_CLIENT_SECRET=' "$envfile" | tail -n1 | cut -d= -f2- || true)"
  if [[ -z "$plain" ]]; then
    plain="$(willekeurig)"
    sed -i '/^MEALIE_OIDC_CLIENT_SECRET=/d' "$envfile"
    echo "MEALIE_OIDC_CLIENT_SECRET=$plain" >> "$envfile"
    rm -f "$dir/oidc_mealie_secret.digest"
    echo "Aangemaakt: MEALIE_OIDC_CLIENT_SECRET in .env"
  fi
  if [[ -f "$dir/oidc_mealie_secret.digest" ]]; then echo "Bestaat al: oidc_mealie_secret.digest"; else
    docker run --rm "$AUTHELIA_IMAGE" authelia crypto hash generate pbkdf2 --variant sha512 --password "$plain" \
      | sed -n 's/^Digest: //p' | tr -d '\n' > "$dir/oidc_mealie_secret.digest"
    [[ -s "$dir/oidc_mealie_secret.digest" ]] || { echo "Hashen van het client secret mislukt"; exit 1; }
    chmod 600 "$dir/oidc_mealie_secret.digest"; echo "Aangemaakt: oidc_mealie_secret.digest"
  fi
else
  echo "Let op: geen .env gevonden; maak eerst .env aan en draai dit script opnieuw."
fi

# Redis-wachtwoord: Redis krijgt het uit .env, Authelia uit secrets/redis_password
if [[ -f "$envfile" ]]; then
  rpw="$(grep -E '^AUTHELIA_REDIS_PASSWORD=' "$envfile" | tail -n1 | cut -d= -f2- || true)"
  if [[ -z "$rpw" ]]; then
    rpw="$(willekeurig)"
    sed -i '/^AUTHELIA_REDIS_PASSWORD=/d' "$envfile"
    echo "AUTHELIA_REDIS_PASSWORD=$rpw" >> "$envfile"
    echo "Aangemaakt: AUTHELIA_REDIS_PASSWORD in .env"
  fi
  printf '%s' "$rpw" > "$dir/redis_password"; chmod 600 "$dir/redis_password"
  echo "Bijgewerkt: redis_password (zelfde als in .env)"
fi

users="$dir/users_database.yml"
if [[ -f "$users" ]]; then
  echo "Bestaat al: users_database.yml"
else
  read -rp "Gebruikersnaam (bv. vincent): " gebruiker
  read -rp "Volledige naam: " naam
  read -rp "E-mailadres: " mail
  read -rsp "Wachtwoord: " wachtwoord; echo
  hash=$(docker run --rm "$AUTHELIA_IMAGE" authelia crypto hash generate argon2 --password "$wachtwoord" | sed -n 's/^Digest: //p')
  [[ -n "$hash" ]] || { echo "Hashen mislukt"; exit 1; }
  cat > "$users" <<YAML
users:
  ${gebruiker}:
    disabled: false
    displayname: '${naam}'
    password: '${hash}'
    email: '${mail}'
    groups:
      - admins
YAML
  chmod 600 "$users"; echo "Aangemaakt: users_database.yml (gebruiker $gebruiker)"
fi
