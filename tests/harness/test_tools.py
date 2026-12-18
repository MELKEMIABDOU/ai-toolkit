import time
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import BaseModel

from ai_toolkit.core.ports.agent import ToolCall
from ai_toolkit.harness.tools import Tool, ToolRegistry


class EchoArgs(BaseModel):
    text: str


def make_tool(name: str, func: Callable[[Any], str]) -> Tool:
    return Tool(name, f"outil {name}", EchoArgs, func)


def slow(args: EchoArgs) -> str:
    time.sleep(2)
    return "fini"


REGISTRY = ToolRegistry(
    [
        make_tool("echo", lambda a: a.text),
        make_tool("boom", lambda a: str(1 / 0)),
        make_tool("slow", slow),
    ],
    max_output_chars=10,
)


def run(name: str, arguments: dict[str, object]) -> tuple[str, bool]:
    outcome = REGISTRY.run(ToolCall("1", name, arguments), timeout=0.2)
    return outcome.content, outcome.is_error


def test_specs_describe_each_tool_with_its_json_schema() -> None:
    spec = REGISTRY.specs()[0]
    assert spec.name == "echo"
    assert spec.parameters["required"] == ["text"]


def test_valid_call_runs_and_long_output_is_truncated() -> None:
    assert run("echo", {"text": "salut"}) == ("salut", False)
    content, is_error = run("echo", {"text": "x" * 50})
    assert content.startswith("x" * 10) and "tronqué" in content and not is_error


@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("inconnu", {}, "Outils disponibles : echo, boom, slow"),
        ("echo", {"texte": "faute"}, "Arguments invalides"),
        ("boom", {"text": "x"}, "ZeroDivisionError"),
        ("slow", {"text": "x"}, "délai de 0.2 s"),
    ],
)
def test_errors_become_messages_for_the_model(
    name: str, arguments: dict[str, object], message: str
) -> None:
    content, is_error = run(name, arguments)
    assert is_error and message in content


def test_duplicate_tool_names_are_refused() -> None:
    with pytest.raises(ValueError, match="double"):
        ToolRegistry([make_tool("echo", str), make_tool("echo", str)])
