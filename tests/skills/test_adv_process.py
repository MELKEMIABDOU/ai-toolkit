from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import BaseModel

from ai_toolkit.core.ports.agent import ToolCall
from ai_toolkit.harness.tools import ToolRegistry
from ai_toolkit.skills.adv.process import euros, make_process_order_tool, order_summary
from ai_toolkit.skills.adv.schema import OrderLine, PurchaseOrder

ORDER = PurchaseOrder(
    customer="Société Fictive",
    order_number="BC-7",
    order_date=None,
    lines=[OrderLine(reference="CARTON", description=None, quantity="12", unit_price="18,40 €")],
)


class FakeLLM:
    """`StructuredLLM` factice : renvoie toujours le même bon de commande."""

    def __init__(self, order: PurchaseOrder) -> None:
        self.order = order
        self.documents: list[str] = []

    def generate_json[T: BaseModel](self, system: str, prompt: str, schema: type[T]) -> T:
        self.documents.append(prompt)
        return schema.model_validate(self.order.model_dump())


def test_euros_uses_french_format() -> None:
    assert euros(Decimal("1234.5")) == "1 234,50 €"


def test_summary_computes_the_total_in_code() -> None:
    summary = order_summary(ORDER)

    assert "- CARTON : 12 x 18,40 € = 220,80 €" in summary
    assert "Total HT (avant remise éventuelle) : 220,80 €" in summary
    assert "Commande : BC-7, date : à vérifier" in summary


def test_unreadable_number_is_flagged_not_guessed() -> None:
    bad = OrderLine(reference="X1", description=None, quantity="une douzaine", unit_price="5 €")
    order = ORDER.model_copy(update={"lines": [*ORDER.lines, bad]})

    summary = order_summary(order)

    assert "Total HT (avant remise éventuelle) : 220,80 €" in summary
    assert "À vérifier (nombre illisible) : X1" in summary


def test_tool_reads_the_file_then_extracts(tmp_path: Path) -> None:
    (tmp_path / "bc7.txt").write_text("Commande BC-7 : 12 cartons à 18,40 € HT.", encoding="utf-8")
    llm = FakeLLM(ORDER)
    registry = ToolRegistry([make_process_order_tool(llm, tmp_path)])

    outcome = registry.run(ToolCall("c1", "process_order", {"path": "bc7.txt"}), timeout=5)

    assert not outcome.is_error
    assert "220,80 €" in outcome.content
    assert llm.documents == ["Commande BC-7 : 12 cartons à 18,40 € HT."]


@pytest.mark.parametrize("path", ["../secret.txt", "/etc/passwd"])
def test_tool_refuses_files_outside_the_folder(tmp_path: Path, path: str) -> None:
    llm = FakeLLM(ORDER)
    registry = ToolRegistry([make_process_order_tool(llm, tmp_path)])

    outcome = registry.run(ToolCall("c1", "process_order", {"path": path}), timeout=5)

    assert outcome.is_error and "Accès refusé" in outcome.content
    assert llm.documents == []  # rien n'est envoyé au modèle
