"""Discuter avec l'agent dans le terminal : `uv run python -m ai_toolkit.harness.chat`."""

import argparse
import json
import logging
import time
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path

from ai_toolkit.core.llm.config import build_agent_llm
from ai_toolkit.core.llm.http import ProviderError
from ai_toolkit.core.ports.agent import AgentMessage, ToolCallingLLM
from ai_toolkit.harness.capabilities import (
    BUILTIN,
    Capability,
    Context,
    assemble,
    web_from_settings,
)
from ai_toolkit.harness.journal import JsonlJournal
from ai_toolkit.harness.loop import AgentResult, recent_history, run_agent
from ai_toolkit.harness.mcp import mcp_capabilities
from ai_toolkit.harness.tools import ToolRegistry
from ai_toolkit.harness.web import with_sources

EXIT_WORDS = {"", "exit", "quit", "q"}
logger = logging.getLogger(__name__)


def build_registry(root: Path | None, extra: Sequence[Capability] = ()) -> ToolRegistry:
    """Les capacités intégrées et `extra`, assemblées pour le dossier `root`.

    Moindre privilège : `read_file` n'existe que si l'on donne un dossier, et une capacité dont
    les permissions ne sont pas autorisées est écartée.
    """
    assembly = assemble([*BUILTIN, *extra], Context(files_dir=root))
    for name in assembly.refused:
        logger.warning("Capacité refusée (permission non autorisée) : %s", name)
    return assembly.registry


def trace_lines(messages: Sequence[AgentMessage]) -> list[str]:
    """Ce que l'agent a fait : chaque appel d'outil et son résultat (raccourci)."""
    lines = []
    for message in messages:
        for call in message.tool_calls:
            lines.append(f"  -> {call.name}({json.dumps(call.arguments, ensure_ascii=False)})")
        if message.role == "tool":
            lines.append(f"  <- {message.content[:120]}")
    return lines


def ask(
    llm: ToolCallingLLM,
    registry: ToolRegistry,
    question: str,
    history: Sequence[AgentMessage],
    journal: JsonlJournal,
) -> AgentResult:
    start = time.perf_counter()
    result = run_agent(llm, registry, question, history=history, journal=journal)
    new_messages = result.messages[len(history) + 2 :]  # sans système, historique, question
    for line in trace_lines(new_messages):
        print(line)
    print(f"agent> {with_sources(result.answer, result.messages)}")
    status = "" if result.stop_reason == "final" else f", arrêt : {result.stop_reason}"
    print(
        f"  ({result.steps} tours, {result.input_tokens}+{result.output_tokens} tokens, "
        f"{time.perf_counter() - start:.1f} s{status})"
    )
    return result


def main(argv: Sequence[str] | None = None, llm: ToolCallingLLM | None = None) -> None:
    parser = argparse.ArgumentParser(description="Discuter avec l'agent ai-toolkit.")
    parser.add_argument("--root", type=Path, help="dossier lisible par read_file (sinon : aucun)")
    parser.add_argument("--journal", type=Path, default=Path("logs/agent.jsonl"))
    parser.add_argument("--prompt", help="poser une seule question, puis quitter")
    parser.add_argument("--mcp-config", type=Path, help="serveurs MCP à brancher (mcp.json)")
    parser.add_argument(
        "--web", action="store_true", help="recherche web (TAVILY_API_KEY ou BRAVE_API_KEY)"
    )
    args = parser.parse_args(argv)

    with ExitStack() as stack:
        extra = mcp_capabilities(stack, args.mcp_config) if args.mcp_config else []
        if args.web:
            web = web_from_settings()
            if web is None:
                print("Erreur : --web demande TAVILY_API_KEY ou BRAVE_API_KEY dans .env")
                return
            extra.append(web)
            if args.root:
                print(
                    "Attention : --root et --web ensemble. Le contenu d'un fichier peut partir "
                    "dans une recherche : pas de document confidentiel."
                )
        try:
            registry = build_registry(args.root, extra)
        except RuntimeError as exc:  # un serveur MCP qui ne démarre pas
            print(f"Erreur : {exc}")
            return
        run_chat(llm or build_agent_llm(), registry, args)


def run_chat(llm: ToolCallingLLM, registry: ToolRegistry, args: argparse.Namespace) -> None:
    journal = JsonlJournal(args.journal)
    print(f"Outils : {', '.join(s.name for s in registry.specs())}")

    if args.prompt:
        try:
            ask(llm, registry, args.prompt, (), journal)
        except ProviderError as exc:
            print(f"  Erreur du modèle : {exc}")
        return

    print("Tapez votre question (/reset pour oublier la conversation, Entrée vide pour quitter).")
    history: list[AgentMessage] = []
    while True:
        try:
            question = input("vous> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in EXIT_WORDS:
            break
        if question == "/reset":
            history = []
            print("  (conversation oubliée)")
            continue
        try:
            result = ask(llm, registry, question, history, journal)
        except ProviderError as exc:
            print(f"  Erreur du modèle : {exc}")
            continue
        # Comme l'API : questions et réponses seulement, sans les longs résultats d'outils.
        turn = [AgentMessage("user", question), AgentMessage("assistant", result.answer)]
        kept = recent_history([*history, *turn])
        if len(kept) < len(history) + 2:
            print("  (conversation longue : les plus anciens messages sont oubliés)")
        history = kept


if __name__ == "__main__":
    main()
