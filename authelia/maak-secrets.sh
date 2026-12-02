#!/usr/bin/env bash
# Maakt de secrets en de eerste gebruiker voor Authelia aan in authelia/secrets/.
# Bestaande bestanden worden NIET overschreven.  Gebruik: ./authelia/maak-secrets.sh
set -euo pipefail
dir="$(cd "$(dirname "$0")" && pwd)/secrets"
mkdir -p "$dir" && chmod 700 "$dir"

for naam in session_secret storage_encryption_key jwt_secret; do
  if [[ -f "$dir/$naam" ]]; then echo "Bestaat al: $naam"; continue; fi
  head -c 48 /dev/urandom | base64 | tr -d '\n' > "$dir/$naam"
  chmod 600 "$dir/$naam"; echo "Aangemaakt: $naam"
done

users="$dir/users_database.yml"
if [[ -f "$users" ]]; then
  echo "Bestaat al: users_database.yml"
else
  read -rp "Gebruikersnaam (bv. vincent): " gebruiker
  read -rp "Volledige naam: " naam
  read -rp "E-mailadres: " mail
  read -rsp "Wachtwoord: " wachtwoord; echo
  hash=$(docker run --rm authelia/authelia:4.39.28 authelia crypto hash generate argon2 --password "$wachtwoord" | sed -n 's/^Digest: //p')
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
