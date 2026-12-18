"""Outils de base : calculatrice (sans `eval`) et lecture de fichiers limitée à un dossier."""

import ast
import operator
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field

from ai_toolkit.harness.tools import Tool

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


def calculate(expression: str) -> Decimal:
    """Calcule une expression arithmétique en `Decimal`, sans jamais exécuter de code."""
    if len(expression) > 200:
        raise ValueError("Expression trop longue (200 caractères au maximum).")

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
        raise ValueError(f"Élément non autorisé : {ast.dump(node)[:60]}")

    return walk(ast.parse(expression, mode="eval").body)


class CalculatorArgs(BaseModel):
    expression: str = Field(description="Expression arithmétique, ex. « 1234.5 * 17.5 / 100 »")


def _calculator(args: CalculatorArgs) -> str:
    return format(calculate(args.expression).normalize(), "f")


calculator = Tool(
    name="calculator",
    description=(
        "Calcule exactement une expression arithmétique (+ - * / // % ** et parenthèses). "
        "Le point sert de séparateur décimal. À utiliser pour tout calcul, au lieu de calculer "
        "de tête."
    ),
    args_model=CalculatorArgs,
    func=_calculator,
)


class ReadFileArgs(BaseModel):
    path: str = Field(description="Chemin du fichier, relatif au dossier de travail")


def make_read_file(root: Path, max_bytes: int = 100_000) -> Tool:
    """`read_file` ne peut lire QUE dans `root` (moindre privilège)."""
    base = root.resolve()

    def read_file(args: ReadFileArgs) -> str:
        target = (base / args.path).resolve()
        if not target.is_relative_to(base):
            raise PermissionError("Accès refusé : le fichier est hors du dossier de travail.")
        if not target.is_file():
            raise FileNotFoundError(f"Fichier introuvable : {args.path}")
        if target.stat().st_size > max_bytes:
            raise ValueError(f"Fichier trop gros ({max_bytes} octets au maximum).")
        return target.read_text(encoding="utf-8", errors="replace")

    return Tool(
        name="read_file",
        description="Lit un fichier texte du dossier de travail et renvoie son contenu.",
        args_model=ReadFileArgs,
        func=read_file,
    )
