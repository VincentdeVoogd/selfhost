"""Zet de recepten uit recepten.py in Mealie via de API.

Draait als eenmalige container (docker compose --profile seed run --rm mealie-seed).
Recepten die al bestaan (zelfde naam) worden overgeslagen, dus je kan dit
zo vaak draaien als je wil.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

from recepten import RECEPTEN, to_jsonld

URL = os.getenv("MEALIE_URL", "http://mealie:9000")
TOKEN = os.getenv("MEALIE_API_KEY", "")

if not TOKEN:
    print("MEALIE_API_KEY staat niet in .env: seed overgeslagen.")
    sys.exit(0)

HEADERS = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}


def api(pad, data=None):
    req = urllib.request.Request(
        f"{URL}{pad}",
        data=json.dumps(data).encode() if data is not None else None,
        headers=HEADERS,
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


# Wachten tot Mealie klaar is met opstarten
for poging in range(60):
    try:
        api("/api/app/about")
        break
    except (urllib.error.URLError, ConnectionError):
        time.sleep(2)
else:
    sys.exit("Mealie antwoordt niet na 2 minuten.")

bestaand = {r["name"] for r in api("/api/recipes?page=1&perPage=1000")["items"]}
nieuw = 0
for r in RECEPTEN:
    if r["name"] in bestaand:
        continue
    try:
        api("/api/recipes/create/html-or-json",
            {"data": json.dumps(to_jsonld(r)), "includeTags": True})
        print(f"OK   {r['name']}")
        nieuw += 1
    except urllib.error.HTTPError as e:
        print(f"FOUT {r['name']}: {e.code} {e.read().decode()[:200]}")

print(f"Klaar: {nieuw} nieuw, {len(RECEPTEN) - nieuw} stonden er al.")
