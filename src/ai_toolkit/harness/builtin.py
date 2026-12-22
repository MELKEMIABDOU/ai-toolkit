"""Outils de base : calculatrice (sans `eval`) et lecture de fichiers limitée à un dossier."""

import ast
import operator
import re
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ai_toolkit.harness.tools import Tool, text_part

_OPERATORS: dict[type[ast.operator | ast.unaryop], Callable[..., Decimal]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _round(x: Decimal, digits: Decimal = Decimal(0)) -> Decimal:
    """Arrondi commercial (0,5 vers le haut), pas l'arrondi « bancaire » de Python."""
    if digits != digits.to_integral_value() or not 0 <= digits <= 10:
        raise ValueError("round : nombre de décimales entier, de 0 à 10.")
    return x.quantize(Decimal(1).scaleb(-int(digits)), rounding=ROUND_HALF_UP)


_FUNCTIONS: dict[str, Callable[..., Decimal]] = {
    "abs": abs,
    "round": _round,
    "min": min,
    "max": max,
    "sqrt": lambda x: x.sqrt(),
    "exp": lambda x: x.exp(),
    "ln": lambda x: x.ln(),
    "log10": lambda x: x.log10(),
}
_CONSTANTS = {"pi": Decimal("3.141592653589793238462643383")}
_DECIMAL_COMMA = re.compile(r"(?<=\d),(?=\d)")  # 1234,50 : virgule décimale à la française


def calculate(expression: str) -> Decimal:
    """Calcule une expression arithmétique en `Decimal`, sans jamais exécuter de code."""
    if len(expression) > 200:
        raise ValueError("Expression trop longue (200 caractères au maximum).")
    # Sans nom de fonction, une virgule entre deux chiffres ne peut être que décimale :
    # les petits modèles écrivent souvent « 1234,50 * 17,5 / 100 ».
    if not re.search(r"[A-Za-z_]", expression):
        expression = _DECIMAL_COMMA.sub(".", expression)

    def walk(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(str(node.value))
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("Exposant trop grand (100 au maximum).")
            return _OPERATORS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](walk(node.operand))
        if isinstance(node, ast.Name) and node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCTIONS
            and not node.keywords
            and 1 <= len(node.args) <= 20
        ):
            return _FUNCTIONS[node.func.id](*(walk(arg) for arg in node.args))
        if isinstance(node, ast.Tuple):  # virgule hors d'une fonction : « round(2,5) » mal écrit…
            raise ValueError(
                "Virgule mal placée : écris les décimales avec un point (1234.50) ; la virgule "
                "sépare seulement les arguments d'une fonction, ex. round(216.0375, 2)."
            )
        raise ValueError(f"Élément non autorisé : {ast.dump(node)[:60]}")

    return walk(ast.parse(expression, mode="eval").body)


class CalculatorArgs(BaseModel):
    expression: str = Field(description="Expression arithmétique, ex. « 1234.5 * 17.5 / 100 »")


def _calculator(args: CalculatorArgs) -> str:
    return format(calculate(args.expression).normalize(), "f")


calculator = Tool(
    name="calculator",
    description=(
        "Calcule exactement une expression arithmétique (+ - * / // % ** et parenthèses), "
        "avec les fonctions abs, round(x, décimales), min, max, sqrt, exp, ln, log10 et la "
        "constante pi. Le point sert de séparateur décimal. À utiliser pour tout calcul, au "
        "lieu de calculer de tête."
    ),
    args_model=CalculatorArgs,
    func=_calculator,
)


class ReadFileArgs(BaseModel):
    path: str = Field(description="Chemin du fichier, relatif au dossier de travail")
    part: int = Field(default=1, ge=1, description="Partie à lire (1 pour commencer)")


def make_read_file(root: Path, *, part_chars: int = 3_500, max_bytes: int = 100_000) -> Tool:
    """`read_file` ne lit QUE dans `root` ; un long fichier est renvoyé par parties."""
    base = root.resolve()
    long_file_seen = False

    def schema() -> dict[str, Any]:
        """`part` n'est montré qu'après la lecture d'un long fichier.

        Toujours visible, il gênait granite 3B sur les fichiers courts (« quelle partie voulez-vous
        que je lise ? ») ; jamais visible, granite ne s'en sert pas.
        """
        shown = ReadFileArgs.model_json_schema()
        if not long_file_seen:
            del shown["properties"]["part"]
        return shown

    def read_file(args: ReadFileArgs) -> str:
        nonlocal long_file_seen
        target = (base / args.path).resolve()
        if not target.is_relative_to(base):
            raise PermissionError("Accès refusé : le fichier est hors du dossier de travail.")
        if not target.is_file():
            raise FileNotFoundError(f"Fichier introuvable : {args.path}")
        if target.stat().st_size > max_bytes:
            raise ValueError(f"Fichier trop gros ({max_bytes} octets au maximum).")
        data = target.read_bytes()
        if b"\x00" in data[:8192] or data.startswith(b"%PDF"):
            raise ValueError(
                "Fichier binaire : pour un PDF, Word, Excel ou PowerPoint, utiliser read_document."
            )
        text = data.decode("utf-8", errors="replace")
        if len(text) <= part_chars and args.part == 1:
            return text  # un fichier court est rendu tel quel, sans en-tête
        long_file_seen = long_file_seen or len(text) > part_chars
        return text_part(target.name, text, args.part, part_chars)

    return Tool(
        name="read_file",
        description="Lit un fichier texte du dossier de travail et renvoie son contenu.",
        args_model=ReadFileArgs,
        func=read_file,
        input_schema=schema,
    )
