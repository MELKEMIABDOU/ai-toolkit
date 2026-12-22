"""Contrôle d'ancrage : chaque chiffre de la réponse doit venir d'une source.

Un « chiffre » est un nombre décimal (0,75 · 2.90), un nombre suivi de % (5 %) ou un montant
(742 € · $1,299). Les autres entiers (années, quantités) sont ignorés : trop de fausses alertes.
Une source, c'est la sortie d'un outil (page lue, document, calculatrice) ou une question de
l'utilisateur.

Ce contrôle attrape un chiffre INVENTÉ, pas un vrai chiffre mal attribué (un taux de septembre
présenté comme actuel) : ça demandera un juge.
"""

import re
from collections.abc import Iterable
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

# Un nombre, avec ses séparateurs : 742 · 1 234,50 · 1,234.50
_NUM = r"(?<![\d.,])(?:\d{1,3}(?: \d{3})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,]\d+)*)"
_ANY = re.compile(_NUM)
_MONEY = re.compile(
    rf"(?:[€$£]\s?)({_NUM})|({_NUM})(?=\s?(?:[€$£]|(?:EUR|USD|GBP|euros?|dollars?)\b))",
    re.IGNORECASE,
)
_PERCENT = re.compile(rf"({_NUM})(?=\s?%)")
_DECIMAL = re.compile(r"\d[.,]\d")
_THOUSANDS = re.compile(r"\d{1,3}[.,]\d{3}")  # 1.299 ou 1,299 : ambigu
_SPACES = str.maketrans({"\u00a0": " ", "\u202f": " "})  # espaces insécables


def _to_decimal(text: str) -> Decimal | None:
    text = text.replace(" ", "")
    if "," in text and "." in text:  # 1,234.50 ou 1.234,50 : le premier sépare les milliers
        thousands = "," if text.index(",") < text.index(".") else "."
        text = text.replace(thousands, "")
    try:
        return Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None


def _found(pairs: Iterable[tuple[str, str]]) -> list[tuple[str, Decimal]]:
    """(texte écrit, texte à convertir) → (texte écrit, valeur), sans les nombres illisibles."""
    values = ((written, _to_decimal(text)) for written, text in pairs)
    return [(written, value) for written, value in values if value is not None]


def amounts(text: str) -> list[tuple[str, Decimal]]:
    """Les montants d'argent. « 1.299 € » et « $1,299 » valent 1299."""
    written = [m.group(1) or m.group(2) for m in _MONEY.finditer(text.translate(_SPACES))]
    return _found((w, re.sub("[.,]", "", w) if _THOUSANDS.fullmatch(w) else w) for w in written)


def percentages(text: str) -> list[tuple[str, Decimal]]:
    return _found((m.group(1),) * 2 for m in _PERCENT.finditer(text.translate(_SPACES)))


def numbers(text: str) -> list[tuple[str, Decimal]]:
    """Les nombres décimaux et les pourcentages, tels qu'écrits et sous forme exacte."""
    text = text.translate(_SPACES)
    percents = {m.start() for m in _PERCENT.finditer(text)}
    return _found(
        (m.group(),) * 2
        for m in _ANY.finditer(text)
        if _DECIMAL.search(m.group()) or m.start() in percents
    )


def _source_values(text: str) -> list[Decimal]:
    """Tous les nombres d'une source, entiers compris, avec chaque lecture possible.

    « 1.299 » peut valoir 1,299 ou 1299 ; « 12 250,00 » peut être 12250 ou 12 puis 250.
    """
    written = [m.group() for m in _ANY.finditer(text.translate(_SPACES))]
    readings = [r for w in written for r in (w, *w.split(" "))]
    readings += [re.sub("[.,]", "", w) for w in written if _THOUSANDS.fullmatch(w)]
    return [value for _, value in _found((r, r) for r in readings)]


def _matches(answer: Decimal, source: Decimal) -> bool:
    """Égal, ou arrondi à la précision de la réponse (251,712 → 251,71 ; 2,90 = 2,9)."""
    if answer == source:
        return True
    step = Decimal(1).scaleb(answer.as_tuple().exponent)  # type: ignore[arg-type]
    # Arrondi au plus proche ; troncature seulement pour une réponse avec décimales
    # (sinon « 2 % » serait accepté pour une source à 2,75 %).
    modes = (ROUND_HALF_UP, ROUND_DOWN) if step < 1 else (ROUND_HALF_UP,)
    return any(source.quantize(step, rounding=mode) == answer for mode in modes)


def ungrounded(answer: str, sources: Iterable[str], *, used_tools: bool = True) -> tuple[str, ...]:
    """Les chiffres de la réponse qu'aucune source ne contient (sans doublon, dans l'ordre).

    Sans outil, seuls les montants et les pourcentages comptent : « pi vaut 3,14 » ou un écran de
    15,6 pouces sont de la culture générale, un prix ou un taux doit être vérifié.
    """
    sources = list(sources)
    known = [value for text in sources for _, value in numbers(text)]
    everything = [value for text in sources for value in _source_values(text)]
    money = amounts(answer)
    paid = {written for written, _ in money}
    others = [n for n in (numbers if used_tools else percentages)(answer) if n[0] not in paid]
    missing: list[str] = []
    # Un montant peut être écrit sans son unité dans la source (tableau, calculatrice). Un
    # pourcentage entier, non : « 2 % » serait accepté dès qu'un « 2 » traîne dans la page.
    for found, values in ((money, everything), (others, [*known, *_decimals(everything)])):
        for written, value in found:
            if not any(_matches(value, source) for source in values) and written not in missing:
                missing.append(written)
    return tuple(missing)


def _decimals(values: Iterable[Decimal]) -> list[Decimal]:
    return [value for value in values if value != value.to_integral_value()]
