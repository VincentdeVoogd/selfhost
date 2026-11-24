from flask import Flask, request
import ast
from abc import ABC, abstractmethod
import asyncio

class OngeldigeCode(Exception):
    pass

AANTAL_ARGUMENTEN = {"move": 1, "turn_left":0, "turn_right":0}

toestand = {"x":0, "y":0, "richting": "noord"}
commandos = []
index = 0
RICHTINGEN = ["noord","oost","zuid","west"]
VERSCHUIVINGEN = {"noord": (0,1),"oost":(1,0),"zuid":(0,-1),"west":(-1,0)}

class Commando(ABC):
    @abstractmethod
    def perform(self,toestand):
        ...

    def undo(self, toestand):
        ...

class MoveCommando(Commando):
    def __init__(self,afstand):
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
    def __init__(self,stap):
        self.stap = stap
        self.vorige = None

    def perform(self, toestand):
        self.vorige = dict(toestand)
        i = RICHTINGEN.index(toestand["richting"])
        toestand["richting"] = RICHTINGEN[(i + self.stap) % 4]

    def undo(self, toestand):
        toestand.update(self.vorige)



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
            raise OngeldigeCode(f"Fout: ongeldig argument voor: {functie}")
            
        if functie == "move":
            arg = call.args[0]
            if not (isinstance(arg,ast.Constant)
                    and type(arg.value) is int
                    and arg.value > 0):
                raise OngeldigeCode("Fout: ongeldige argument voor move")

    def maak_commando(self,call):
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
        pas_toe(toestand,actie)
    return toestand

async def werk_alle_robots_af(robots):
    namen = list(robots)
    resultaten = await asyncio.gather(*(werk_robot_af(robots[naam]) for naam in namen))
    return dict(zip(namen,resultaten))

def toon_resultaat():
    vooruit = ""
    if index < len(commandos):
        vooruit = '<button name="actie" value="vooruit">stap vooruit</button>'

    terug = ""
    if index > 0:
        terug = '<button name="actie" value="terug">stap terug</button>'

    return f"""
    <h1>Programma is geldig</h1>
    <pre>Stap {index} van {len(commandos)}
Positie: ({toestand['x']}, {toestand['y']})
Richting: {toestand['richting']}</pre>
    <form method="POST" action="/stap">
        {terug}
        {vooruit}
    </form>
    <a href="/">Nieuw programma</a>
    """
app = Flask(__name__)

@app.route("/", methods=["GET","POST"])
def home():
    global commandos, index
    if request.method == "POST":
        code = request.form["tekst"]

        try:
            if not code.strip():
                return f"""<a href="/">Je hebt geen code ingevoerd</a>"""
            
            boom = ast.parse(code)

        except SyntaxError as fout:
            return f"""
            <h1>syntaxfout</h1>
            <p>{fout}</p>
            <a href="/">Terug</a>
            """
        visitor = RobotVisitor()
        try:
            visitor.visit(boom)
        except OngeldigeCode as fout:
            return f"""
            <h1>ongeldig programma</h1>
            <p>{fout}</p>
            <a href="/">Terug</a>
            """
        commandos = visitor.commandos
        toestand.update({"x": 0, "y": 0, "richting": "noord"})
        index = 0
        return toon_resultaat()

    return """
    <h1>formulier</h1>
    <form method="POST">
        <textarea name="tekst" rows="15" cols="70"></textarea>
        <br>
        <button type="submit">Verzenden</button>
    </form>    

    <form action="/robots">
        <button type="submit">Naar robots</button>
    </form>
    """

@app.route("/stap", methods=["POST"])
def stap():
    global index
    actie = request.form["actie"]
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
            return """<a href="/robots">Je hebt geen code ingevoerd</a>"""

        try:
            boom = ast.parse(code)
        except SyntaxError as fout:
            return f"""
            <h1>syntaxfout</h1>
            <p>{fout}</p>
            <a href="/robots">Terug</a>
            """

        visitor = RobotsVisitor()
        try:
            visitor.visit(boom)
        except OngeldigeCode as fout:
            return f"""
            <h1>ongeldig programma</h1>
            <p>{fout}</p>
            <a href="/robots">Terug</a>
            """

        eindtoestanden = asyncio.run(werk_alle_robots_af(visitor.robots))
        regels = [f"{naam}: positie ({t['x']}, {t['y']}), richting {t['richting']}"
                  for naam, t in eindtoestanden.items()]
        tekst = "\n".join(regels)
        return f"""
        <pre>{tekst}</pre>
        <a href="/robots">Terug</a>
        """

    return """
    <h1>robots</h1>
    <form method="POST">
        <textarea name="tekst" rows="15" cols="70"></textarea>
        <br>
        <button type="submit">Verzenden</button>
    </form>

    <form action="/">
        <button type="submit">Naar robot</button>
    </form>
    """

if __name__ == "__main__":
    app.run(debug=True) 


