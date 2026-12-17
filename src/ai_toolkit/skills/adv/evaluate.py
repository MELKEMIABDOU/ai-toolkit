"""Skill ADV (démo) : évaluation de l'extraction sur 10 bons de commande synthétiques.

Lancer : `uv run python -m ai_toolkit.skills.adv.evaluate` (`LLM_PROVIDER=gemini` pour l'API).
"""

import json
from importlib.resources import files

from ai_toolkit.core.llm.config import LLMSettings, build_llm
from ai_toolkit.core.ports.llm import StructuredLLM
from ai_toolkit.eval.fields import CaseResult, markdown_report, run_cases
from ai_toolkit.skills.adv.extract import PROMPT_VERSION, extract_purchase_order
from ai_toolkit.skills.adv.schema import PurchaseOrder


def load_cases() -> list[tuple[str, str, PurchaseOrder]]:
    text = (files(__package__) / "eval" / "cases.json").read_text(encoding="utf-8")
    return [
        (case["id"], "\n".join(case["document"]), PurchaseOrder.model_validate(case["expected"]))
        for case in json.loads(text)
    ]


def evaluate(llm: StructuredLLM) -> list[CaseResult]:
    return run_cases(load_cases(), lambda document: extract_purchase_order(llm, document))


def main() -> None:
    settings = LLMSettings()
    model = settings.ollama_model if settings.llm_provider == "ollama" else settings.gemini_model
    title = f"Extraction ADV : {settings.llm_provider} / {model} / {PROMPT_VERSION}"
    print(markdown_report(title, evaluate(build_llm(settings))), end="")


if __name__ == "__main__":
    main()
