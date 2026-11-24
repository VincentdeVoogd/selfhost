import ast

class OngeldigeCode(Exception):
    pass

AANTAL_ARUGMENTEN = {"move": 1, "turn_left":0, "turn_right":0}

class RobotVisitor(ast.NodeVisitor):
    def __init__(self):
        self.next_expected_node_type = {"Module"}
        self.huidige_functie = None

    def controleer_oproep(self, call: ast.Call):
        if not isinstance(call.func, ast.Name):
            return

        functie = call.func.id
        if functie not in AANTAL_ARUGMENTEN:
            raise OngeldigeCode(f"Fout: onbekende functie {functie}")
        if len(call.args) != AANTAL_ARUGMENTEN[functie] or call.keywords:
            if functie == "move":
                arg = call.args[0]
                if not (isinstance(arg,ast.Constant)
                        and type(arg.value) is int
                        and arg.value > 0):
                    raise OngeldigeCode("Fout: ongeldige argument voor move")

    def visit(self, node):

        naam = type(node).__name__

        if naam not in self.next_expected_node_type:
            raise OngeldigeCode("Fout: onverwachte knoop " + naam)

        if naam == "Module":
            self.next_expected_node_type = {"Expr"}
        elif naam == "Expr":
            self.next_expected_node_type = {"Call"}
        elif naam == "Call":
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

for code in ["turn_left(2)", "move(2)", "x = 2"]:
    try:
        RobotVisitor().visit(ast.parse(code))
        print(f"{code} -> ok")

    except OngeldigeCode as e:
        print(f"{code} -> {e}")