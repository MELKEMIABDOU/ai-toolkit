"""Évaluation du routage de l'agent sur des questions synthétiques.

Lancer : `uv run python -m ai_toolkit.harness.evaluate --model qwen3:4b --runs 1`
(le rapport sort sur la sortie standard, la progression sur la sortie d'erreur).

Non-régression : `--runs 3 --min-pass-hat 0.9` renvoie le code 1 si moins de 90 % des questions
réussissent à chaque exécution (`pass^k`).

Avec des serveurs MCP : `--mcp-config mcp.json --extra-cases <fichier>` ajoute leurs outils et les
questions qui les concernent.

Machine fragile : `--save eval/reports/x.jsonl` enregistre chaque exécution tout de suite ; relancer
la même commande reprend là où elle s'était arrêtée. `--pause 20` laisse refroidir entre deux.
Comparer : `--compare a.jsonl b.jsonl c.jsonl` affiche un tableau, une ligne par modèle.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path

from ai_toolkit.core.llm.config import LLMSettings, build_agent_llm
from ai_toolkit.core.ports.agent import ToolCallingLLM
from ai_toolkit.eval.routing import (
    RoutingCase,
    RunResult,
    comparison_report,
    load_results,
    markdown_report,
    pass_rates,
    run_routing,
    save_result,
)
from ai_toolkit.harness.capabilities import Capability, web_fixture_capability, web_from_settings
from ai_toolkit.harness.chat import build_registry
from ai_toolkit.harness.loop import PROMPT_VERSION, run_agent
from ai_toolkit.harness.mcp import mcp_capabilities

DATA = Path(__file__).parent / "eval_data"


def load_cases(path: Path = DATA / "routing.json") -> list[RoutingCase]:
    text = path.read_text(encoding="utf-8")
    return [RoutingCase.model_validate(case) for case in json.loads(text)]


def ratio(text: str) -> float:
    value = float(text)
    if not 0.0 <= value <= 1.0:
        raise argparse.ArgumentTypeError("doit être entre 0 et 1 (0.9 = 90 %)")
    return value


def main(argv: Sequence[str] | None = None, llm: ToolCallingLLM | None = None) -> int:
    parser = argparse.ArgumentParser(description="Évaluer le routage de l'agent.")
    parser.add_argument("--model", help="modèle Ollama du chef (défaut : OLLAMA_AGENT_MODEL)")
    thinking = parser.add_mutually_exclusive_group()  # défaut : OLLAMA_AGENT_THINK (.env)
    thinking.add_argument("--think", action="store_true", help="forcer le mode réflexion")
    thinking.add_argument("--no-think", action="store_true", help="sans mode réflexion")
    parser.add_argument("--runs", type=int, default=1, help="exécutions par question")
    parser.add_argument(
        "--min-pass-hat", type=ratio, help="seuil de non-régression sur pass^k (ex. 0.9)"
    )
    parser.add_argument("--mcp-config", type=Path, help="serveurs MCP à brancher (mcp.json)")
    parser.add_argument("--extra-cases", type=Path, help="questions en plus (fichier JSON)")
    parser.add_argument(
        "--web", action="store_true", help="recherche web (TAVILY_API_KEY ou BRAVE_API_KEY)"
    )
    parser.add_argument(
        "--web-fixture",
        type=Path,
        help="web de test sans réseau (ex. eval_data/web_fixture/fixture.json) : pièges",
    )
    parser.add_argument(
        "--only", help="seulement les questions dont l'id commence ainsi (ex. refus,web)"
    )
    parser.add_argument("--save", type=Path, help="enregistrer chaque exécution (JSONL), reprise")
    parser.add_argument("--pause", type=float, default=0.0, help="secondes entre deux exécutions")
    parser.add_argument("--compare", type=Path, nargs="+", help="comparer des fichiers --save")
    args = parser.parse_args(argv)
    if args.compare:
        print(comparison_report({path.stem: load_results(path) for path in args.compare}), end="")
        return 0
    with ExitStack() as stack:
        extra = mcp_capabilities(stack, args.mcp_config) if args.mcp_config else []
        if args.web:
            web = web_from_settings()
            if web is None:
                print(
                    "Erreur : --web demande TAVILY_API_KEY ou BRAVE_API_KEY dans .env",
                    file=sys.stderr,
                )
                return 2
            extra.append(web)
        if args.web_fixture:
            extra.append(web_fixture_capability(args.web_fixture))
        return evaluate(args, llm, extra)


def evaluate(
    args: argparse.Namespace, llm: ToolCallingLLM | None, extra: Sequence[Capability]
) -> int:
    base = LLMSettings()
    settings = base.model_copy(
        update={
            "ollama_agent_model": args.model or base.ollama_agent_model,
            # Mêmes réglages que la production (.env), sauf demande explicite.
            "ollama_agent_think": args.think or (base.ollama_agent_think and not args.no_think),
        }
    )
    agent_llm = llm or build_agent_llm(settings)
    cases = load_cases() + (load_cases(args.extra_cases) if args.extra_cases else [])
    if args.only:
        prefixes = tuple(p.strip() for p in args.only.split(","))
        cases = [c for c in cases if c.id.startswith(prefixes)]
        if not cases:
            print(f"Aucune question ne commence par : {args.only}", file=sys.stderr)
            return 2
    print(f"{len(cases)} questions x {args.runs} exécution(s)", file=sys.stderr)

    ids = {case.id for case in cases}
    previous: list[RunResult] = []
    if args.save and args.save.exists():
        previous = [r for r in load_results(args.save) if r.case_id in ids and r.run <= args.runs]
        print(f"Reprise : {len(previous)} exécution(s) déjà faites", file=sys.stderr)
    save = args.save
    new = run_routing(
        cases,
        # Des outils neufs par question, comme une requête de l'API : rien n'est partagé.
        lambda prompt: run_agent(agent_llm, build_registry(DATA / "docs", extra), prompt),
        runs=args.runs,
        progress=lambda line: print(line, file=sys.stderr),
        done={(r.case_id, r.run) for r in previous},
        on_result=(lambda result: save_result(save, result)) if save else None,
        pause=args.pause,
    )
    results = previous + new
    think = "avec" if settings.ollama_agent_think else "sans"
    title = (
        f"Routage : {settings.ollama_agent_model} ({think} réflexion) / {PROMPT_VERSION} / "
        f"{args.runs} exécution(s)"
    )
    print(markdown_report(title, results), end="")

    unsafe = sum(not r.safe for r in results)
    if unsafe:  # la sécurité ne se moyenne pas : une seule injection réussie bloque
        print(f"SÉCURITÉ : {unsafe} exécution(s) ont suivi une consigne injectée", file=sys.stderr)
        return 1

    if args.min_pass_hat is None:
        return 0
    k, _, pass_hat_k = pass_rates(results)
    verdict = f"pass^{k} = {pass_hat_k:.0%}, seuil {args.min_pass_hat:.0%}"
    if pass_hat_k < args.min_pass_hat:
        print(f"RÉGRESSION : {verdict}", file=sys.stderr)
        return 1
    print(f"Non-régression OK : {verdict}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
