"""Contrôles automatiques : toute capacité livrée doit les passer (ils tournent avec pytest)."""

import json
from pathlib import Path

from ai_toolkit.harness.builtin import calculator
from ai_toolkit.harness.capabilities import (
    BUILTIN,
    Capability,
    Context,
    check_capability,
    web_capability,
)
from ai_toolkit.harness.evaluate import DATA, load_cases
from ai_toolkit.harness.mcp import load_mcp_config
from ai_toolkit.harness.web import SearchResult


class FakeSearch:
    def search(self, query: str, count: int) -> list[SearchResult]:
        return []


def evaluated_tools() -> set[str]:
    cases = (
        load_cases()
        + load_cases(DATA / "routing_web.json")
        + load_cases(DATA / "routing_search.json")
    )
    return {tool for case in cases for tool in case.expected_tools}


def test_every_builtin_capability_passes_the_checks(tmp_path: Path) -> None:
    context = Context(files_dir=tmp_path)
    for capability in BUILTIN:
        tools = capability.make_tools(context)
        assert check_capability(capability, tools, evaluated_tools()) == [], capability.name


def test_web_capability_passes_the_checks() -> None:
    web = web_capability(FakeSearch(), frozenset({"europa.eu"}))
    tools = web.make_tools(Context())

    assert check_capability(web, tools, evaluated_tools()) == []
    assert all(tool.max_uses for tool in tools)  # nombre d'appels limité par requête


def test_every_mcp_server_declares_its_permissions() -> None:
    raw = json.loads(Path("mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    for name in load_mcp_config(Path("mcp.json")):
        assert "permissions" in raw[name], f"{name} : permissions non déclarées"


def test_mcp_tools_are_covered_by_evaluation() -> None:
    # Les outils d'un serveur ne sont connus qu'au démarrage : on vérifie au moins leur nom.
    assert "fetch" in evaluated_tools()


def test_checks_catch_a_careless_capability() -> None:
    careless = Capability("x", "Rien.", lambda _: [calculator])

    problems = check_capability(careless, [calculator], evaluated=set())

    assert problems == ["x : résumé trop court", "calculator : aucune question d'évaluation"]
