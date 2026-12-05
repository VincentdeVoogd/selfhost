"""Zet de recepten uit recepten.py in Mealie via de API.

Draait als eenmalige container (docker compose --profile seed run --rm mealie-seed).
Recepten die al bestaan (zelfde naam) worden overgeslagen, dus je kan dit
zo vaak draaien als je wil.
"""
import json
import os
import sys
import re
import time
import unicodedata
import urllib.error
import uuid
from pathlib import Path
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


AFBEELDINGEN = Path(__file__).parent / "afbeeldingen"


def bestandsnaam(naam):
    """'Chili con carne' -> 'chili-con-carne' (zelfde regel als de afbeeldingen)."""
    s = unicodedata.normalize("NFKD", naam).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def zoek_afbeelding(naam):
    for ext in ("jpg", "jpeg", "png", "webp"):
        pad = AFBEELDINGEN / f"{bestandsnaam(naam)}.{ext}"
        if pad.exists():
            return pad
    return None


def upload_afbeelding(slug, pad):
    """PUT /api/recipes/{slug}/image als multipart/form-data."""
    grens = uuid.uuid4().hex
    ext = pad.suffix.lstrip(".")
    body = (
        f"--{grens}\r\nContent-Disposition: form-data; name=\"extension\"\r\n\r\n{ext}\r\n"
        f"--{grens}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{pad.name}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + pad.read_bytes() + f"\r\n--{grens}--\r\n".encode()
    req = urllib.request.Request(
        f"{URL}/api/recipes/{slug}/image",
        data=body,
        headers={"Authorization": f"Bearer {TOKEN}",
                 "Content-Type": f"multipart/form-data; boundary={grens}"},
        method="PUT",
    )
    urllib.request.urlopen(req, timeout=60).read()


# Wachten tot Mealie klaar is met opstarten
for poging in range(60):
    try:
        api("/api/app/about")
        break
    except (urllib.error.URLError, ConnectionError):
        time.sleep(2)
else:
    sys.exit("Mealie antwoordt niet na 2 minuten.")

def lijst():
    return {r["name"]: r for r in api("/api/recipes?page=1&perPage=1000")["items"]}


try:
    bestaand = lijst()
except urllib.error.HTTPError as e:
    if e.code in (401, 403):
        sys.exit("Mealie weigert het token (HTTP %d). Controleer MEALIE_API_KEY in .env "
                 "of maak een nieuw token aan (Profiel > API Tokens)." % e.code)
    raise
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

# Afbeeldingen: enkel voor recepten die in Mealie nog geen afbeelding hebben,
# zodat een foto die je zelf in Mealie uploadde nooit overschreven wordt.
fotos = 0
for naam, recept in lijst().items():
    pad = zoek_afbeelding(naam)
    if pad is None or recept.get("image"):
        continue
    try:
        upload_afbeelding(recept["slug"], pad)
        print(f"FOTO {naam}")
        fotos += 1
    except urllib.error.HTTPError as e:
        print(f"FOUT foto {naam}: {e.code} {e.read().decode()[:200]}")

print(f"Klaar: {nieuw} nieuwe recepten, {fotos} afbeeldingen toegevoegd.")
