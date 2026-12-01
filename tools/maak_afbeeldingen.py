"""Maakt per recept een illustratie in mealie-seed/afbeeldingen/.

Gebruik:  python tools/maak_afbeeldingen.py
Vereist:  Pillow, rsvg-convert, npm (eenmalig om de Noto Emoji op te halen)

Nieuw recept? Voeg het toe aan EMOJI hieronder: [hoofdgerecht, bijgerechten...]
als Unicode-codepoints (bv. "1F357" = kippenbout). Bestaande afbeeldingen
worden niet overschreven.
"""
import re
import subprocess
import sys
import tarfile
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "mealie-seed"
UIT = SEED / "afbeeldingen"
CACHE = Path.home() / ".cache" / "noto-emoji"
sys.path.insert(0, str(SEED))
from recepten import RECEPTEN  # noqa: E402

EMOJI = {
 "Kip gerookte paprika & knoflook met rijst": ["1F357","1F35A","1F9C4","1F336"],
 "Soja-honing-gember kip met rijst": ["1F357","1F36F","1F35A","1F966"],
 "Snelle kipcurry met rijst": ["1F35B","1F357","1F9C5"],
 "Mexicaanse kip met rijst": ["1F357","1F33D","1F34B","1F336"],
 "Ovenkip citroen-tijm (meal prep 3–4 dagen)": ["1F357","1F34B","1F33F","1F35A"],
 "Overnight oats met platte kaas": ["1F963","1F34C","1F95C"],
 "Roerei met kaas op toast": ["1F373","1F35E","1F9C0"],
 "Havermoutpap met banaan en pindakaas": ["1F963","1F34C","1F36F","1F95C"],
 "Eiwitpannenkoeken": ["1F95E","1F34C","1F95A"],
 "Skyr-bowl met granola en fruit": ["1F963","1FAD0","1F353"],
 "Ontbijtwraps met ei en ham": ["1F32F","1F95A","1F953"],
 "Tonijnsalade-sandwich": ["1F96A","1F41F","1F9C5"],
 "Sardines op toast met tomaat": ["1F96B","1F35E","1F345","1F34B"],
 "Kip-wraps met paprika en kaas": ["1F32F","1F357","1FAD1","1F9C0"],
 "Pastasalade met kip en pesto": ["1F957","1F357","1F345","1F952"],
 "Linzensoep met worst": ["1F372","1F32D","1F955"],
 "Gebakken rijst met ei en erwten": ["1F35A","1F95A","1F9C5"],
 "Spaghetti bolognese (meal prep)": ["1F35D","1F345","1F9C4","1F9C0"],
 "Chili con carne": ["1F372","1F336","1F33D","1F35A"],
 "Ovenschotel kip, aardappel en broccoli": ["1F357","1F954","1F966"],
 "Pasta met tonijn en tomatensaus": ["1F35D","1F41F","1F345"],
 "Gehaktballen in tomatensaus met puree": ["1F9C6","1F954","1F345"],
 "Zalm uit de oven met rijst en groenten": ["1F41F","1F35A","1F34B","1F966"],
 "Kalkoengehakt-curry met kikkererwten": ["1F35B","1F96C","1F9C4"],
 "Wokschotel met kip en noedels": ["1F35C","1F357","1F966","1FAD1"],
 "Shakshuka met brood": ["1F373","1F345","1FAD1","1F35E"],
 "Kip in roomsaus met champignons en pasta": ["1F35D","1F344","1F357"],
 "Burrito bowl met gehakt": ["1F32F","1F33D","1F35A","1F336"],
 "Bulkshake banaan-pindakaas": ["1F95B","1F34C","1F95C"],
 "Platte kaas met pindakaas en fruit": ["1F963","1F95C","1F353","1FAD0"],
 "Gekookte eieren (meal prep)": ["1F95A","1F95A","1F9C2"],
 "Hummus met wortelsticks en pita": ["1F963","1F955","1FAD3"],
 "Rijstwafels met kwark en honing": ["1FAD3","1F36F","1F34C"],
 "Bananenbrood met havermout": ["1F35E","1F34C","1F95A"],
}

BG = {"Ontbijt": "#FCE7C8", "Lunch": "#D9EFDC", "Avondeten": "#F6DCCD", "Snack": "#DCE3F7"}
W, H = 1200, 800


def slug(naam):
    s = unicodedata.normalize("NFKD", naam).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def sprite():
    pad = CACHE / "package" / "sprites" / "all.svg"
    if not pad.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        subprocess.run(["npm", "pack", "@svgmoji/noto@3.2.0"], cwd=CACHE, check=True,
                       capture_output=True)
        with tarfile.open(next(CACHE.glob("svgmoji-noto-*.tgz"))) as t:
            t.extractall(CACHE, filter="data")
    return pad.read_text()


def emoji(cp, size, _svg={}):
    png = CACHE / "png" / f"{cp}.png"
    if not png.exists():
        if not _svg:
            _svg["s"] = sprite()
        s = _svg["s"]
        m = re.search(r'<svg [^>]*id="%s"[^>]*>' % cp, s)
        if not m:
            sys.exit(f"Emoji {cp} niet gevonden")
        frag = s[m.start():s.index("</svg>", m.end()) + 6]
        frag = re.sub(r' id="%s"' % cp, "", frag, count=1)
        if "xmlns:xlink" not in frag.split(">", 1)[0]:
            frag = frag.replace("<svg ", '<svg xmlns:xlink="http://www.w3.org/1999/xlink" ', 1)
        svg = CACHE / f"{cp}.svg"
        svg.write_text(frag)
        png.parent.mkdir(exist_ok=True)
        subprocess.run(["rsvg-convert", "-w", "360", "-h", "360", str(svg), "-o", str(png)], check=True)
    return Image.open(png).convert("RGBA").resize((size, size), Image.LANCZOS)


def met_schaduw(im, e, x, y):
    sh = Image.new("RGBA", e.size, (0, 0, 0, 0))
    sh.putalpha(e.getchannel("A").point(lambda a: a * 0.25))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)), (x + 8, y + 14))
    im.alpha_composite(e, (x, y))


def main():
    ontbreekt = [r["name"] for r in RECEPTEN if r["name"] not in EMOJI]
    if ontbreekt:
        sys.exit("Geen emoji gekozen voor: " + ", ".join(ontbreekt))
    nieuw = 0
    for r in RECEPTEN:
        doel = UIT / f"{slug(r['name'])}.jpg"
        if any((UIT / f"{slug(r['name'])}.{e}").exists() for e in ("jpg", "jpeg", "png", "webp")):
            continue
        cps = EMOJI[r["name"]]
        im = Image.new("RGBA", (W, H), BG[r.get("category", "Avondeten")])
        d = ImageDraw.Draw(im)
        d.ellipse((230, 110, 830, 710), fill="#FFFFFF")
        d.ellipse((270, 150, 790, 670), outline="#ECECEC", width=6)
        met_schaduw(im, emoji(cps[0], 440), 310, 180)
        for cp, (x, y) in zip(cps[1:], [(820, 90), (860, 330), (820, 560), (60, 520)]):
            met_schaduw(im, emoji(cp, 220), x, y)
        im.convert("RGB").save(doel, quality=88)
        print("nieuw:", doel.name)
        nieuw += 1
    print(f"{nieuw} nieuwe afbeelding(en)")


if __name__ == "__main__":
    main()
