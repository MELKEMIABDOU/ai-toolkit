"""Skill ADV (démo) : extraction d'un bon de commande avec n'importe quel `StructuredLLM`."""

from importlib.resources import files

from ai_toolkit.core.ports.llm import StructuredLLM
from ai_toolkit.skills.adv.schema import PurchaseOrder

PROMPT_VERSION = "extract_po.v1"


def load_prompt(version: str = PROMPT_VERSION) -> str:
    return (files(__package__) / "prompts" / f"{version}.md").read_text(encoding="utf-8")


def extract_purchase_order(llm: StructuredLLM, document: str) -> PurchaseOrder:
    return llm.generate_json(load_prompt(), document, PurchaseOrder)
