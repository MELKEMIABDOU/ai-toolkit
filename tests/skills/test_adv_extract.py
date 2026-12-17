from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel

from ai_toolkit.skills.adv.extract import extract_purchase_order, load_prompt
from ai_toolkit.skills.adv.schema import PurchaseOrder

ORDER_JSON = (
    '{"customer": "Société Fictive Industrie", "order_number": "BC-0001",'
    ' "order_date": "15/12/2026",'
    ' "lines": [{"reference": "REF-42", "description": null,'
    ' "quantity": "1 200", "unit_price": "1 234,50 €"}]}'
)


class FakeLLM:
    """`StructuredLLM` factice : valide une réponse fixe avec le schéma demandé."""

    def __init__(self) -> None:
        self.system = ""

    def generate_json[T: BaseModel](self, system: str, prompt: str, schema: type[T]) -> T:
        self.system = system
        return schema.model_validate_json(ORDER_JSON)


def test_prompt_is_loaded_from_versioned_file() -> None:
    assert "telle qu'elle est écrite" in load_prompt()


def test_extract_uses_the_prompt_and_converts_numbers() -> None:
    llm = FakeLLM()

    order = extract_purchase_order(llm, "texte du bon de commande")

    assert isinstance(order, PurchaseOrder)
    assert llm.system == load_prompt()
    assert order.lines[0].quantity_value == Decimal("1200")
    assert order.lines[0].unit_price_value == Decimal("1234.50")


def test_core_never_imports_skills() -> None:
    """ADR 0002 : `core` reste générique."""
    for path in Path("src/ai_toolkit/core").rglob("*.py"):
        assert "ai_toolkit.skills" not in path.read_text(encoding="utf-8"), path
