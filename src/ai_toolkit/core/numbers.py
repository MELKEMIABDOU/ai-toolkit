"""Conversion des nombres écrits au format français (« 1 234,50 € ») en `Decimal`."""

import re
from decimal import Decimal, InvalidOperation

_SPACES = re.compile(r"\s")  # \s couvre aussi les espaces insécables
_CURRENCY = re.compile(r"(€|eur|euros?)$", re.IGNORECASE)


def parse_decimal_fr(text: str) -> Decimal:
    """Convertit « 1 234,50 € », « 1.234,50 », « 12,5 » ou « 1234.5 » en `Decimal`.

    Le séparateur décimal est le dernier « , » ou « . » ; l'autre sert de séparateur
    de milliers. Lève `ValueError` si le texte n'est pas un nombre.
    """
    cleaned = _CURRENCY.sub("", _SPACES.sub("", text))
    if "," in cleaned and "." in cleaned:
        decimal_sep = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
        thousands_sep = "." if decimal_sep == "," else ","
        cleaned = cleaned.replace(thousands_sep, "").replace(decimal_sep, ".")
    elif cleaned.count(",") == 1:
        cleaned = cleaned.replace(",", ".")
    elif cleaned.count(".") > 1:
        cleaned = cleaned.replace(".", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        raise ValueError(f"Nombre invalide : {text!r}") from None
