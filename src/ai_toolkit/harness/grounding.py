"""Contrôle d'ancrage : chaque chiffre de la réponse doit venir d'une source.

Un « chiffre » est un nombre décimal (0,75 · 2.90) ou un nombre suivi de % (5 %). Les entiers
isolés (années, quantités) sont ignorés : trop de fausses alertes. Une source, c'est la sortie
d'un outil (page lue, document, calculatrice) ou une question de l'utilisateur.

Ce contrôle attrape un chiffre INVENTÉ, pas un vrai chiffre mal attribué (un taux de septembre
présenté comme actuel) : ça demandera un juge.
"""

import re
from collections.abc import Iterable
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

_NUMBER = re.compile(r"\d+(?:[.,]\d+)+|\d+(?=\s?%)")
_SPACES = str.maketrans({"\u00a0": " ", "\u202f": " "})  # espaces insécables


def _to_decimal(text: str) -> Decimal | None:
    if "," in text and "." in text:  # 1,234.50 ou 1.234,50 : le premier sépare les milliers
        thousands = "," if text.index(",") < text.index(".") else "."
        text = text.replace(thousands, "")
    try:
        return Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None


def numbers(text: str) -> list[tuple[str, Decimal]]:
    """Les chiffres d'un texte, tels qu'écrits et sous forme exacte."""
    found = []
    for match in _NUMBER.finditer(text.translate(_SPACES)):
        value = _to_decimal(match.group())
        if value is not None:
            found.append((match.group(), value))
    return found


def _matches(answer: Decimal, source: Decimal) -> bool:
    """Égal, ou arrondi à la précision de la réponse (251,712 → 251,71 ; 2,90 = 2,9)."""
    if answer == source:
        return True
    step = Decimal(1).scaleb(answer.as_tuple().exponent)  # type: ignore[arg-type]
    # Arrondi au plus proche ; troncature seulement pour une réponse avec décimales
    # (sinon « 2 % » serait accepté pour une source à 2,75 %).
    modes = (ROUND_HALF_UP, ROUND_DOWN) if step < 1 else (ROUND_HALF_UP,)
    return any(source.quantize(step, rounding=mode) == answer for mode in modes)


def ungrounded(answer: str, sources: Iterable[str]) -> tuple[str, ...]:
    """Les chiffres de la réponse qu'aucune source ne contient (sans doublon, dans l'ordre)."""
    known = [value for text in sources for _, value in numbers(text)]
    missing: list[str] = []
    for written, value in numbers(answer):
        if not any(_matches(value, source) for source in known) and written not in missing:
            missing.append(written)
    return tuple(missing)
