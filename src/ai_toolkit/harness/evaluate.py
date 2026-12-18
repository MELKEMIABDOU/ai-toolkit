"""Évaluation du routage de l'agent sur des questions synthétiques.

Lancer : `uv run python -m ai_toolkit.harness.evaluate --model qwen3:4b --runs 1`
(le rapport sort sur la sortie standard, la progression sur la sortie d'erreur).
"""

import argparse
import json
import sys
from pathlib import Path

from ai_toolkit.core.llm.config import LLMSettings, build_agent_llm
from ai_toolkit.eval.routing import RoutingCase, markdown_report, run_routing
from ai_toolkit.harness.chat import build_registry
from ai_toolkit.harness.loop import PROMPT_VERSION, run_agent

DATA = Path(__file__).parent / "eval_data"


def load_cases() -> list[RoutingCase]:
    text = (DATA / "routing.json").read_text(encoding="utf-8")
    return [RoutingCase.model_validate(case) for case in json.loads(text)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluer le routage de l'agent.")
    parser.add_argument("--model", help="modèle Ollama du chef (défaut : OLLAMA_AGENT_MODEL)")
    parser.add_argument("--no-think", action="store_true", help="modèle sans mode réflexion")
    parser.add_argument("--runs", type=int, default=1, help="exécutions par question")
    args = parser.parse_args()

    base = LLMSettings()
    settings = base.model_copy(
        update={
            "ollama_agent_model": args.model or base.ollama_agent_model,
            "ollama_agent_think": not args.no_think,
        }
    )
    llm = build_agent_llm(settings)
    registry = build_registry(DATA / "docs")
    cases = load_cases()
    print(f"{len(cases)} questions x {args.runs} exécution(s)", file=sys.stderr)

    results = run_routing(
        cases,
        lambda prompt: run_agent(llm, registry, prompt),
        runs=args.runs,
        progress=lambda line: print(line, file=sys.stderr),
    )
    think = "sans" if args.no_think else "avec"
    title = (
        f"Routage : {settings.ollama_agent_model} ({think} réflexion) / {PROMPT_VERSION} / "
        f"{args.runs} exécution(s)"
    )
    print(markdown_report(title, results), end="")


if __name__ == "__main__":
    main()
