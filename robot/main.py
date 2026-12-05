from flask import Flask, request
from html import escape
from abc import ABC, abstractmethod
import ast
import asyncio
import time


# ======================================================================
#  Gegevens en Command pattern (stap 3 en 4)
# ======================================================================

class OngeldigeCode(Exception):
    pass


AANTAL_ARGUMENTEN = {"move": 1, "turn_left": 0, "turn_right": 0}

# Grenzen, zodat één bezoeker de server niet kan overbelasten (de app is publiek).
MAX_AFSTAND = 20            # hoogste n in move(n)
MAX_INSTRUCTIES = 100       # instructies per programma (stap voor stap)
MAX_INSTRUCTIES_ROBOTS = 20 # elke actie duurt 1 s, dus dit houdt een aanvraag kort
MAX_ROBOTS = 8
MAX_BORD = 60               # hoe ver een robot van (0, 0) mag gaan (in vakjes)

toestand = {"x": 0, "y": 0, "richting": "noord"}
vorige = dict(toestand)          # toestand vóór de laatste klik (voor de animatie)
commandos = []
pad = [(0, 0)]                   # alle posities van het hele programma (voor het bord)
index = 0
RICHTINGEN = ["noord", "oost", "zuid", "west"]
VERSCHUIVINGEN = {"noord": (0, 1), "oost": (1, 0), "zuid": (0, -1), "west": (-1, 0)}


class Commando(ABC):
    @abstractmethod
    def perform(self, toestand):
        ...

    @abstractmethod
    def undo(self, toestand):
        ...


class MoveCommando(Commando):
    def __init__(self, afstand):
        self.afstand = afstand
        self.vorige = None

    def perform(self, toestand):
        self.vorige = dict(toestand)
        dx, dy = VERSCHUIVINGEN[toestand["richting"]]
        toestand["x"] += dx * self.afstand
        toestand["y"] += dy * self.afstand

    def undo(self, toestand):
        toestand.update(self.vorige)


class DraaiCommando(Commando):
    def __init__(self, stap):
        self.stap = stap
        self.vorige = None

    def perform(self, toestand):
        self.vorige = dict(toestand)
        i = RICHTINGEN.index(toestand["richting"])
        toestand["richting"] = RICHTINGEN[(i + self.stap) % 4]

    def undo(self, toestand):
        toestand.update(self.vorige)


# ======================================================================
#  Visitor voor stap 2 tot en met 4:  move(2), turn_left(), ...
# ======================================================================

class RobotVisitor(ast.NodeVisitor):
    def __init__(self):
        self.next_expected_node_type = {"Module"}
        self.huidige_functie = None
        self.commandos = []

    def controleer_oproep(self, call: ast.Call):
        if not isinstance(call.func, ast.Name):
            return

        functie = call.func.id
        if functie not in AANTAL_ARGUMENTEN:
            raise OngeldigeCode(f"Fout: onbekende functie {functie}")

        if len(call.args) != AANTAL_ARGUMENTEN[functie] or call.keywords:
            raise OngeldigeCode(f"Fout: ongeldig argument voor {functie}")

        if functie == "move":
            arg = call.args[0]
            if not (isinstance(arg, ast.Constant)
                    and type(arg.value) is int
                    and arg.value > 0):
                raise OngeldigeCode("Fout: ongeldig argument voor move")
            if arg.value > MAX_AFSTAND:
                raise OngeldigeCode(f"Fout: move mag maximaal {MAX_AFSTAND} stappen zijn")

    def maak_commando(self, call):
        functie = call.func.id
        if functie == "move":
            self.commandos.append(MoveCommando(call.args[0].value))
        elif functie == "turn_right":
            self.commandos.append(DraaiCommando(1))
        elif functie == "turn_left":
            self.commandos.append(DraaiCommando(-1))

    def visit(self, node):
        naam = type(node).__name__

        if naam not in self.next_expected_node_type:
            raise OngeldigeCode("Fout: onverwachte knoop " + naam)

        if naam == "Module":
            self.next_expected_node_type = {"Expr"}
        elif naam == "Expr":
            self.next_expected_node_type = {"Call"}
        elif naam == "Call":
            self.controleer_oproep(node)
            if isinstance(node.func, ast.Name):
                self.maak_commando(node)
            self.next_expected_node_type = {"Name"}
        elif naam == "Name":
            self.huidige_functie = node.id
            self.next_expected_node_type = {"Load"}
        elif naam == "Load":
            if self.huidige_functie == "move":
                self.next_expected_node_type = {"Constant"}
            else:
                self.next_expected_node_type = {"Expr"}
        elif naam == "Constant":
            self.next_expected_node_type = {"Expr"}

        for kind in ast.iter_child_nodes(node):
            self.visit(kind)


# ======================================================================
#  Visitor voor stap 5:  a.move(2), b.turn_left(), ...
# ======================================================================

class RobotsVisitor(ast.NodeVisitor):
    def __init__(self):
        self.next_expected_node_type = {"Module"}
        self.huidige_functie = None
        self.aantal_loads = 0
        self.robots = {}

    def controleer_oproep(self, call):
        if not (isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)):
            return

        functie = call.func.attr
        if functie not in AANTAL_ARGUMENTEN:
            raise OngeldigeCode(f"Fout: onbekende functie {functie}")
        if len(call.args) != AANTAL_ARGUMENTEN[functie] or call.keywords:
            raise OngeldigeCode(f"Fout: ongeldig argument voor {functie}")
        if functie == "move":
            arg = call.args[0]
            if not (isinstance(arg, ast.Constant)
                    and type(arg.value) is int
                    and arg.value > 0):
                raise OngeldigeCode("Fout: ongeldig argument voor move")
            if arg.value > MAX_AFSTAND:
                raise OngeldigeCode(f"Fout: move mag maximaal {MAX_AFSTAND} stappen zijn")

    def voeg_actie_toe(self, call):
        if not (isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)):
            return

        robot = call.func.value.id
        functie = call.func.attr
        if functie == "move":
            actie = ("move", call.args[0].value)
        elif functie == "turn_right":
            actie = ("turn_right",)
        elif functie == "turn_left":
            actie = ("turn_left",)
        self.robots.setdefault(robot, []).append(actie)

    def visit(self, node):
        naam = type(node).__name__

        if naam not in self.next_expected_node_type:
            raise OngeldigeCode("Fout: onverwachte knoop " + naam)

        if naam == "Module":
            self.next_expected_node_type = {"Expr"}
        elif naam == "Expr":
            self.next_expected_node_type = {"Call"}
        elif naam == "Call":
            self.controleer_oproep(node)
            self.voeg_actie_toe(node)
            self.next_expected_node_type = {"Attribute"}
        elif naam == "Attribute":
            self.huidige_functie = node.attr
            self.next_expected_node_type = {"Name"}
        elif naam == "Name":
            self.aantal_loads = 0
            self.next_expected_node_type = {"Load"}
        elif naam == "Load":
            self.aantal_loads += 1
            if self.aantal_loads == 1:
                self.next_expected_node_type = {"Load"}
            elif self.huidige_functie == "move":
                self.next_expected_node_type = {"Constant"}
            else:
                self.next_expected_node_type = {"Expr"}
        elif naam == "Constant":
            self.next_expected_node_type = {"Expr"}

        for kind in ast.iter_child_nodes(node):
            self.visit(kind)


# ======================================================================
#  Asynchroon deel (stap 5)
# ======================================================================

async def voer_actie_uit(actie):
    await asyncio.sleep(1)
    return actie


def pas_toe(toestand, actie):
    if actie[0] == "move":
        dx, dy = VERSCHUIVINGEN[toestand["richting"]]
        toestand["x"] += dx * actie[1]
        toestand["y"] += dy * actie[1]
    else:
        stap = 1 if actie[0] == "turn_right" else -1
        i = RICHTINGEN.index(toestand["richting"])
        toestand["richting"] = RICHTINGEN[(i + stap) % 4]


async def werk_robot_af(acties):
    toestand = {"x": 0, "y": 0, "richting": "noord"}
    for actie in acties:
        actie = await voer_actie_uit(actie)
        pas_toe(toestand, actie)
    return toestand


async def werk_alle_robots_af(robots):
    namen = list(robots)
    resultaten = await asyncio.gather(*(werk_robot_af(robots[naam]) for naam in namen))
    return dict(zip(namen, resultaten))


def bereken_pad(acties):
    """Alle posities van één robot, enkel om te tekenen."""
    t = {"x": 0, "y": 0, "richting": "noord"}
    punten = [(0, 0)]
    for actie in acties:
        pas_toe(t, actie)
        punten.append((t["x"], t["y"]))
    return punten


def controleer_bord(pad):
    """Weigert programma's die te ver van het startpunt gaan (te groot bord)."""
    if any(abs(x) > MAX_BORD or abs(y) > MAX_BORD for x, y in pad):
        raise OngeldigeCode(f"Fout: de robot mag maximaal {MAX_BORD} vakjes van (0, 0) gaan")


def beschrijf(commando):
    if isinstance(commando, MoveCommando):
        return f"move({commando.afstand})"
    return "turn_right()" if commando.stap == 1 else "turn_left()"


# ======================================================================
#  Uiterlijk: stijl, robot en bord
# ======================================================================

CSS = """
:root {
  --papier: #F2F5F0;
  --vlak: #FBFCFA;
  --lijn: #CBD5CD;
  --inkt: #16232B;
  --gedempt: #586971;
  --accent: #1B8A8A;
  --accent-inkt: #FFFFFF;
  --amber: #FFB020;
  --fout: #8F1D17;
  --fout-vlak: #FBEAE8;
  --toekomst: #7A8A91;
}
@media (prefers-color-scheme: dark) {
  :root {
    --papier: #0F1A1F;
    --vlak: #13222A;
    --lijn: #2B424C;
    --inkt: #E6EEF0;
    --gedempt: #93A7AF;
    --accent: #37B3B0;
    --accent-inkt: #06201F;
    --fout: #FFB4AB;
    --fout-vlak: #3A1F1C;
    --toekomst: #7F949C;
  }
}
* { box-sizing: border-box; }
html { color-scheme: light dark; }
body {
  margin: 0;
  min-height: 100vh;
  background: var(--papier);
  color: var(--inkt);
  font: 16px/1.55 "Segoe UI", system-ui, -apple-system, sans-serif;
}
.pagina { max-width: 1040px; margin: 0 auto; padding: 1.5rem 1.25rem 4rem; }

.kop { display: flex; align-items: center; gap: 1rem; margin-bottom: 1rem; }
.logo { width: 52px; height: 52px; flex: none; }
h1, h2 {
  font-family: Rockwell, "Rockwell Nova", "Roboto Slab", Georgia, serif;
  letter-spacing: -0.01em;
  line-height: 1.2;
}
h1 { font-size: 1.75rem; margin: 0; }
h2 { font-size: 1.2rem; margin: 0 0 .7rem; }
.nav { display: flex; gap: 1.6rem; border-bottom: 1px solid var(--lijn); margin-bottom: 2rem; }
.nav a {
  color: var(--gedempt); text-decoration: none; padding: .5rem 0;
  border-bottom: 3px solid transparent; margin-bottom: -1px; font-weight: 600;
}
.nav a:hover { color: var(--inkt); }
.nav a[aria-current="page"] { color: var(--inkt); border-bottom-color: var(--accent); }

.werkblad { display: grid; grid-template-columns: minmax(250px, 340px) 1fr; gap: 2.5rem; align-items: start; }
.werkblad.omgekeerd { grid-template-columns: 1fr minmax(250px, 340px); }
@media (max-width: 760px) {
  .werkblad, .werkblad.omgekeerd { grid-template-columns: 1fr; gap: 1.5rem; }
}
.inleiding { color: var(--gedempt); max-width: 60ch; margin: 0 0 1.5rem; }

textarea {
  display: block; width: 100%; min-height: 15rem; resize: vertical;
  padding: 1rem; border-radius: 6px; border: 1px solid var(--lijn);
  background: var(--vlak); color: var(--inkt);
  font: 15px/1.6 ui-monospace, "Cascadia Code", Consolas, monospace; tab-size: 4;
}
textarea:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.acties { display: flex; flex-wrap: wrap; gap: .6rem; margin-top: 1rem; }
.knop {
  font: inherit; font-weight: 600; cursor: pointer; text-decoration: none;
  display: inline-block; padding: .6rem 1.1rem; border-radius: 8px;
  border: 1px solid var(--lijn); background: var(--vlak); color: var(--inkt);
}
.knop:hover:not(:disabled) { border-color: var(--accent); }
.knop.hoofd { background: var(--accent); border-color: var(--accent); color: var(--accent-inkt); }
.knop:disabled { opacity: .4; cursor: not-allowed; }
.knop:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }

.instructies { margin: 0; }
.instructies dt { margin-top: .9rem; }
.instructies dd { margin: .1rem 0 0; color: var(--gedempt); }
code, pre {
  font-family: ui-monospace, "Cascadia Code", Consolas, monospace; font-size: .95em;
}
.regel { color: var(--gedempt); margin: 0 0 .4rem; }

.programma { list-style: none; margin: 0; padding: 0; counter-reset: stap; }
.programma li {
  counter-increment: stap; display: flex; gap: .8rem; padding: .3rem .7rem;
  border-left: 4px solid var(--lijn); color: var(--gedempt);
  font-family: ui-monospace, "Cascadia Code", Consolas, monospace; font-size: .95rem;
}
.programma li::before { content: counter(stap); min-width: 1.5rem; text-align: right; opacity: .7; }
.programma li.klaar { border-left-color: var(--accent); color: var(--inkt); }
.programma li.volgende { border-left-color: var(--amber); color: var(--inkt); font-weight: 700; }
.stand {
  margin: 1.25rem 0; padding: .8rem 1rem; line-height: 1.6;
  background: var(--vlak); border: 1px solid var(--lijn); border-radius: 6px;
}
.bediening { display: flex; gap: .6rem; margin: 0; }

.melding { background: var(--fout-vlak); border-left: 4px solid var(--fout); padding: 1rem 1.2rem; border-radius: 4px; max-width: 60ch; }
.melding p { margin: 0; color: var(--fout); font-weight: 600; }

svg.bord { display: block; width: 100%; height: auto; max-width: 660px; }
.bord .vlak { fill: var(--vlak); stroke: var(--lijn); stroke-width: 1.5; }
.bord .rooster { stroke: var(--lijn); stroke-width: 1; opacity: .7; }
.bord .as { fill: var(--gedempt); font: 12px "Segoe UI", system-ui, sans-serif; text-anchor: middle; }
.bord .as.links { text-anchor: end; }
.bord .start { fill: none; stroke: var(--inkt); stroke-width: 2; stroke-dasharray: 3 6; stroke-linecap: round; opacity: .65; }
.bord .toekomst { fill: none; stroke: var(--toekomst); stroke-width: 3; stroke-dasharray: 1 9; stroke-linecap: round; stroke-linejoin: round; }
.bord .gelopen { fill: none; stroke-width: 11; stroke-linecap: round; stroke-linejoin: round; opacity: .42; }
.bord .badge text { fill: #fff; font: 700 11px "Segoe UI", system-ui, sans-serif; text-anchor: middle; }
.robot { transform: translate(var(--x), var(--y)) rotate(var(--a)); animation: glij .55s cubic-bezier(.3, .7, .25, 1) both; }
@keyframes glij { from { transform: translate(var(--vx), var(--vy)) rotate(var(--va)); } }
@media (prefers-reduced-motion: reduce) { .robot { animation: none; } }

.legenda { display: flex; flex-wrap: wrap; gap: 1.4rem; list-style: none; margin: .9rem 0 0; padding: 0; color: var(--gedempt); font-size: .9rem; }
.legenda li { display: flex; align-items: center; gap: .5rem; }
.legenda svg { width: 34px; height: 14px; }
"""

# Robotkleuren: lijf en donkere rand
ROBOTKLEUREN = [
    {"lijf": "#1B8A8A", "donker": "#0E4A4D"},
    {"lijf": "#7A5BD0", "donker": "#40298C"},
    {"lijf": "#C2417A", "donker": "#7B1F4B"},
    {"lijf": "#2E8B57", "donker": "#175235"},
]

CEL = 64        # grootte van één vakje op het bord
RAND = 30       # ruimte links voor de y-labels
MIN_VAKJES = 6  # het bord is minstens zo breed en hoog


def robot_onderdelen(lijf, donker):
    """Tekening van de robot, kijkend naar boven (noord), gecentreerd op (0, 0)."""
    sporen = "".join(
        f'<line x1="-26" y1="{y}" x2="-17" y2="{y}"/><line x1="17" y1="{y}" x2="26" y2="{y}"/>'
        for y in (-14, -6, 2, 10, 18)
    )
    return f"""
    <rect x="-26" y="-22" width="9" height="44" rx="3" fill="{donker}"/>
    <rect x="17" y="-22" width="9" height="44" rx="3" fill="{donker}"/>
    <g stroke="{lijf}" stroke-width="1.6" opacity=".6">{sporen}</g>
    <path d="M-6 -27 L0 -35 L6 -27 Z" fill="#FFB020" stroke="{donker}" stroke-width="1.5" stroke-linejoin="round"/>
    <rect x="-18" y="-20" width="36" height="40" rx="10" fill="{lijf}" stroke="{donker}" stroke-width="2"/>
    <path d="M-13 -17 H4" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".4"/>
    <rect x="-12.5" y="-14" width="25" height="14" rx="5.5" fill="#10242B"/>
    <circle cx="-5.5" cy="-7" r="3.2" fill="#FFB020"/>
    <circle cx="5.5" cy="-7" r="3.2" fill="#FFB020"/>
    <circle cx="-4.6" cy="-7.9" r="1" fill="#fff" opacity=".8"/>
    <circle cx="6.4" cy="-7.9" r="1" fill="#fff" opacity=".8"/>
    <rect x="-9.5" y="4" width="19" height="11" rx="3" fill="{donker}"/>
    <circle cx="-4.5" cy="9.5" r="1.8" fill="#FFB020"/>
    <circle cx="0" cy="9.5" r="1.8" fill="#7FE0C8"/>
    <circle cx="4.5" cy="9.5" r="1.8" fill="#FFFFFF"/>
    """


def hoek_van(richting):
    return RICHTINGEN.index(richting) * 90


def teken_bord(robots):
    """Tekent het bord met één of meer robots.

    Elke robot is een dictionary met: naam, pad (lijst posities), tot (hoeveel
    posities al gelopen zijn), toestand, vorige (of None) en kleur."""
    punten = [p for r in robots for p in r["pad"]] or [(0, 0)]
    minx = min(x for x, _ in punten)
    maxx = max(x for x, _ in punten)
    miny = min(y for _, y in punten)
    maxy = max(y for _, y in punten)

    breed = maxx - minx + 3                   # één vakje marge rondom
    hoog = maxy - miny + 3
    extra_b = max(0, MIN_VAKJES - breed)
    extra_h = max(0, MIN_VAKJES - hoog)
    x0 = minx - 1 - extra_b // 2              # x-waarde van de meest linkse kolom
    y1 = maxy + 1 + extra_h // 2              # y-waarde van de bovenste rij
    breed += extra_b
    hoog += extra_h

    def px(x):
        return RAND + (x - x0 + 0.5) * CEL

    def py(y):
        return (y1 - y + 0.5) * CEL

    totaal_b = RAND + breed * CEL
    totaal_h = hoog * CEL + 26
    d = [f'<svg class="bord" viewBox="0 0 {totaal_b} {totaal_h}" role="img" '
         f'aria-label="Bord met de robot" xmlns="http://www.w3.org/2000/svg">']
    d.append(f'<rect class="vlak" x="{RAND}" y="0" width="{breed * CEL}" height="{hoog * CEL}" rx="4"/>')

    for i in range(1, breed):
        x = RAND + i * CEL
        d.append(f'<line class="rooster" x1="{x}" y1="0" x2="{x}" y2="{hoog * CEL}"/>')
    for j in range(1, hoog):
        y = j * CEL
        d.append(f'<line class="rooster" x1="{RAND}" y1="{y}" x2="{totaal_b}" y2="{y}"/>')
    for i in range(breed):
        d.append(f'<text class="as" x="{px(x0 + i)}" y="{hoog * CEL + 18}">{x0 + i}</text>')
    for j in range(hoog):
        d.append(f'<text class="as links" x="{RAND - 8}" y="{py(y1 - j) + 4}">{y1 - j}</text>')

    d.append(f'<circle class="start" cx="{px(0)}" cy="{py(0)}" r="27"/>')

    # paden: eerst het stuk dat nog moet komen, dan het afgelegde stuk
    for r in robots:
        alle = " ".join(f"{px(x)},{py(y)}" for x, y in r["pad"])
        gelopen = " ".join(f"{px(x)},{py(y)}" for x, y in r["pad"][:r["tot"]])
        d.append(f'<polyline class="toekomst" points="{alle}"/>')
        d.append(f'<polyline class="gelopen" stroke="{r["kleur"]["lijf"]}" points="{gelopen}"/>')

    # robots bovenop
    for r in robots:
        t = r["toestand"]
        v = r["vorige"] or t
        x, y, a = px(t["x"]), py(t["y"]), hoek_van(t["richting"])
        vx, vy = px(v["x"]), py(v["y"])
        verschil = (RICHTINGEN.index(t["richting"]) - RICHTINGEN.index(v["richting"])) % 4
        if verschil == 3:
            verschil = -1
        va = a - verschil * 90
        stijl = f"--x:{x}px;--y:{y}px;--a:{a}deg;--vx:{vx}px;--vy:{vy}px;--va:{va}deg"
        naam = r.get("naam")
        titel = (f"Robot {naam}" if naam else "Robot") + \
            f", positie ({t['x']}, {t['y']}), richting {t['richting']}"
        d.append(f'<g class="robot" style="{stijl}" transform="translate({x} {y}) rotate({a})">'
                 f'<title>{escape(titel)}</title>'
                 f'<g transform="scale(.92)">{robot_onderdelen(r["kleur"]["lijf"], r["kleur"]["donker"])}</g></g>')
        if naam:
            d.append(f'<g class="badge" transform="translate({x - 21} {y - 21})">'
                     f'<circle r="10" fill="{r["kleur"]["donker"]}"/>'
                     f'<text y="4">{escape(naam)}</text></g>')

    d.append("</svg>")
    return "".join(d)


def legenda():
    return """
    <ul class="legenda">
      <li><svg viewBox="0 0 34 14"><line x1="3" y1="7" x2="31" y2="7" stroke="#1B8A8A" stroke-width="9" stroke-linecap="round" opacity=".42"/></svg>afgelegd</li>
      <li><svg viewBox="0 0 34 14"><line x1="3" y1="7" x2="31" y2="7" stroke="var(--toekomst)" stroke-width="3" stroke-dasharray="1 8" stroke-linecap="round"/></svg>nog te lopen</li>
      <li><svg viewBox="0 0 34 14"><circle cx="17" cy="7" r="6" fill="none" stroke="var(--inkt)" stroke-width="2" stroke-dasharray="3 5" stroke-linecap="round" opacity=".65"/></svg>startpunt (0, 0)</li>
    </ul>
    """


def pagina(titel, inhoud, actief="stap"):
    logo = ('<svg class="logo" viewBox="-30 -34 60 62" aria-hidden="true"><g transform="scale(.92)">'
            + robot_onderdelen(ROBOTKLEUREN[0]["lijf"], ROBOTKLEUREN[0]["donker"]) + "</g></svg>")

    def tab(naam, href, label):
        huidig = ' aria-current="page"' if actief == naam else ""
        return f'<a href="{href}"{huidig}>{label}</a>'

    return (
        '<!doctype html><html lang="nl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(titel)}</title><style>{CSS}</style></head><body>"
        '<div class="pagina">'
        f'<div class="kop">{logo}<h1>Robot programmeertool</h1></div>'
        f'<nav class="nav">{tab("stap", "/", "Stap voor stap")}{tab("robots", "/robots", "Meerdere robots")}</nav>'
        f"{inhoud}</div></body></html>"
    )


def fout_pagina(titel, melding, terug, actief):
    inhoud = f"""
    <div class="melding">
      <h2>{escape(titel)}</h2>
      <p>{escape(melding)}</p>
    </div>
    <div class="acties"><a class="knop hoofd" href="{terug}">Terug naar het programma</a></div>
    """
    return pagina(titel, inhoud, actief)


def invoer_pagina(actie, voorbeeld, instructies, actief, extra_knop):
    voorbeeld_attr = escape(voorbeeld).replace("\n", "&#10;")
    inhoud = f"""
    <p class="inleiding">Schrijf een programma voor de robot. Daarna ga je er stap voor stap doorheen
    en zie je waar de robot staat.</p>
    <div class="werkblad omgekeerd">
      <form method="POST" action="{actie}">
        <label class="regel" for="code">Programma</label>
        <textarea id="code" name="tekst" spellcheck="false" placeholder="{escape(voorbeeld.splitlines()[0])}"></textarea>
        <div class="acties">
          <button class="knop hoofd" type="submit">Analyseer programma</button>
          <button class="knop" type="button" id="voorbeeld" data-code="{voorbeeld_attr}">Voorbeeld invullen</button>
          {extra_knop}
        </div>
      </form>
      <div>
        <h2>Instructies</h2>
        <dl class="instructies">{instructies}</dl>
      </div>
    </div>
    <script>
      document.getElementById("voorbeeld").addEventListener("click", function () {{
        document.getElementById("code").value = this.dataset.code;
      }});
    </script>
    """
    return pagina("Robot programmeertool", inhoud, actief)


# ======================================================================
#  Pagina's
# ======================================================================

def toon_resultaat():
    robot = {
        "pad": pad, "tot": index + 1, "toestand": toestand,
        "vorige": vorige, "kleur": ROBOTKLEUREN[0],
    }
    bord = teken_bord([robot])

    items = []
    for i, c in enumerate(commandos):
        klasse = "klaar" if i < index else ("volgende" if i == index else "wacht")
        items.append(f'<li class="{klasse}">{beschrijf(c)}</li>')
    lijst = "".join(items) or '<li class="wacht">(geen instructies)</li>'

    stand = "\n".join([
        f"Stap {index} van {len(commandos)}",
        f"Positie: ({toestand['x']}, {toestand['y']})",
        f"Richting: {toestand['richting']}",
    ])
    terug_uit = "disabled" if index <= 0 else ""
    vooruit_uit = "disabled" if index >= len(commandos) else ""

    inhoud = f"""
    <div class="werkblad">
      <div>
        <h2>Programma is geldig</h2>
        <ol class="programma">{lijst}</ol>
        <pre class="stand">{stand}</pre>
        <form class="bediening" method="POST" action="/stap">
          <button class="knop" name="actie" value="terug" {terug_uit}>stap terug</button>
          <button class="knop hoofd" name="actie" value="vooruit" {vooruit_uit}>stap vooruit</button>
        </form>
        <div class="acties"><a class="knop" href="/">Nieuw programma</a></div>
      </div>
      <div>
        {bord}
        {legenda()}
      </div>
    </div>
    """
    return pagina("Programma is geldig", inhoud, "stap")


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024   # grotere aanvragen krijgen 413

VOORBEELD_STAP = "move(2)\nturn_right()\nmove(3)\nturn_left()\nmove(1)"
INSTRUCTIES_STAP = """
    <dt><code>move(n)</code></dt><dd>n stappen vooruit, met n een geheel getal van 1 tot 20</dd>
    <dt><code>turn_left()</code></dt><dd>een kwartslag naar links</dd>
    <dt><code>turn_right()</code></dt><dd>een kwartslag naar rechts</dd>
    <dt>Startpositie</dt><dd>(0, 0), kijkend naar het noorden</dd>
    <dt>Grenzen</dt><dd>maximaal 100 instructies, en de robot blijft binnen 60 vakjes van het startpunt</dd>
"""

VOORBEELD_ROBOTS = "a.move(2)\nb.turn_right()\na.turn_left()\nb.move(4)\na.move(1)"
INSTRUCTIES_ROBOTS = """
    <dt><code>a.move(n)</code></dt><dd>robot a gaat n stappen vooruit (n van 1 tot 20)</dd>
    <dt><code>b.turn_left()</code></dt><dd>robot b draait een kwartslag naar links</dd>
    <dt><code>b.turn_right()</code></dt><dd>robot b draait een kwartslag naar rechts</dd>
    <dt>Robots</dt><dd>elke naam is een eigen robot; ze starten allemaal op (0, 0) en werken tegelijk</dd>
    <dt>Grenzen</dt><dd>maximaal 8 robots en 20 instructies in totaal</dd>
"""


@app.route("/", methods=["GET", "POST"])
def home():
    global commandos, index, pad, vorige
    if request.method == "POST":
        code = request.form["tekst"]

        if not code.strip():
            return fout_pagina("Geen code ingevoerd", "Je hebt geen code ingevoerd.", "/", "stap")

        try:
            boom = ast.parse(code)
        except SyntaxError as fout:
            return fout_pagina("Syntaxfout", str(fout), "/", "stap")

        visitor = RobotVisitor()
        try:
            visitor.visit(boom)
        except OngeldigeCode as fout:
            return fout_pagina("Ongeldig programma", str(fout), "/", "stap")

        if len(visitor.commandos) > MAX_INSTRUCTIES:
            return fout_pagina("Ongeldig programma",
                               f"Fout: maximaal {MAX_INSTRUCTIES} instructies", "/", "stap")

        # het hele pad vooraf berekenen, enkel om het bord te kunnen tekenen
        kopie = {"x": 0, "y": 0, "richting": "noord"}
        nieuw_pad = [(0, 0)]
        for c in visitor.commandos:
            c.perform(kopie)
            nieuw_pad.append((kopie["x"], kopie["y"]))
        try:
            controleer_bord(nieuw_pad)
        except OngeldigeCode as fout:
            return fout_pagina("Ongeldig programma", str(fout), "/", "stap")

        commandos = visitor.commandos
        pad = nieuw_pad
        toestand.update({"x": 0, "y": 0, "richting": "noord"})
        vorige = dict(toestand)
        index = 0

        return toon_resultaat()

    extra = '<a class="knop" href="/robots">Meerdere robots</a>'
    return invoer_pagina("/", VOORBEELD_STAP, INSTRUCTIES_STAP, "stap", extra)


@app.route("/stap", methods=["POST"])
def stap():
    global index, vorige
    actie = request.form["actie"]
    vorige = dict(toestand)
    if actie == "vooruit" and index < len(commandos):
        commandos[index].perform(toestand)
        index += 1
    elif actie == "terug" and index > 0:
        index -= 1
        commandos[index].undo(toestand)
    return toon_resultaat()


@app.route("/robots", methods=["GET", "POST"])
def robots():
    if request.method == "POST":
        code = request.form["tekst"]

        if not code.strip():
            return fout_pagina("Geen code ingevoerd", "Je hebt geen code ingevoerd.", "/robots", "robots")

        try:
            boom = ast.parse(code)
        except SyntaxError as fout:
            return fout_pagina("Syntaxfout", str(fout), "/robots", "robots")

        visitor = RobotsVisitor()
        try:
            visitor.visit(boom)
        except OngeldigeCode as fout:
            return fout_pagina("Ongeldig programma", str(fout), "/robots", "robots")

        totaal = sum(len(acties) for acties in visitor.robots.values())
        try:
            if len(visitor.robots) > MAX_ROBOTS:
                raise OngeldigeCode(f"Fout: maximaal {MAX_ROBOTS} robots")
            if totaal > MAX_INSTRUCTIES_ROBOTS:
                raise OngeldigeCode(f"Fout: maximaal {MAX_INSTRUCTIES_ROBOTS} instructies")
            for acties in visitor.robots.values():
                controleer_bord(bereken_pad(acties))
        except OngeldigeCode as fout:
            return fout_pagina("Ongeldig programma", str(fout), "/robots", "robots")

        begin = time.perf_counter()
        eindtoestanden = asyncio.run(werk_alle_robots_af(visitor.robots))
        duur = time.perf_counter() - begin

        regels = [f"{naam}: positie ({t['x']}, {t['y']}), richting {t['richting']}"
                  for naam, t in eindtoestanden.items()]
        tekst = "\n".join(regels)

        tekenlijst = []
        for i, (naam, t) in enumerate(eindtoestanden.items()):
            robot_pad = bereken_pad(visitor.robots[naam])
            tekenlijst.append({
                "naam": naam, "pad": robot_pad, "tot": len(robot_pad), "toestand": t,
                "vorige": None, "kleur": ROBOTKLEUREN[i % len(ROBOTKLEUREN)],
            })
        bord = teken_bord(tekenlijst)
        duur_tekst = f"{duur:.1f}".replace(".", ",")

        inhoud = f"""
        <div class="werkblad">
          <div>
            <h2>Resultaat</h2>
            <pre class="stand">{escape(tekst)}</pre>
            <p class="regel">Alle robots samen waren klaar in {duur_tekst} seconden.</p>
            <div class="acties"><a class="knop" href="/robots">Nieuw programma</a></div>
          </div>
          <div>
            {bord}
            {legenda()}
          </div>
        </div>
        """
        return pagina("Resultaat", inhoud, "robots")

    extra = '<a class="knop" href="/">Stap voor stap</a>'
    return invoer_pagina("/robots", VOORBEELD_ROBOTS, INSTRUCTIES_ROBOTS, "robots", extra)


if __name__ == "__main__":
    app.run()