from decimal import Decimal

import pytest

from ai_toolkit.core.numbers import parse_decimal_fr


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12", "12"),
        ("12,5", "12.5"),
        ("1 234,50 €", "1234.50"),
        ("1\u202f234,50\u00a0€", "1234.50"),  # espaces insécables (fine et normale)
        ("1.234,50", "1234.50"),
        ("1,234.50", "1234.50"),
        ("1234.5", "1234.5"),
        ("1.234.567", "1234567"),
        ("-3,20 EUR", "-3.20"),
    ],
)
def test_parse_decimal_fr(text: str, expected: str) -> None:
    assert parse_decimal_fr(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["", "abc", "12,5,3", "€"])
def test_invalid_number_raises(text: str) -> None:
    with pytest.raises(ValueError, match="invalide"):
        parse_decimal_fr(text)
