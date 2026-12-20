import json
import sys
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

from ai_toolkit.core.ports.agent import ToolCall
from ai_toolkit.harness.capabilities import Context, assemble
from ai_toolkit.harness.mcp import McpServer, McpServerConfig, load_mcp_config, mcp_capabilities
from ai_toolkit.harness.tools import ToolRegistry

DEMO_SERVER = Path(__file__).parent / "mcp_servers" / "demo.py"
DEMO = McpServerConfig(command=sys.executable, args=[str(DEMO_SERVER)])


@pytest.fixture(scope="module")
def demo() -> Iterator[McpServer]:
    with McpServer("demo", DEMO) as server:
        yield server


def test_mcp_tools_become_registry_tools(demo: McpServer) -> None:
    registry = ToolRegistry(demo.tools(prefix="demo_"))
    specs = {s.name: s for s in registry.specs()}

    assert set(specs) == {"demo_echo", "demo_fail"}
    assert specs["demo_echo"].description == "Renvoie le texte reçu."
    assert specs["demo_echo"].parameters["required"] == ["text"]


def test_mcp_call_goes_through_the_registry(demo: McpServer) -> None:
    registry = ToolRegistry(demo.tools())

    outcome = registry.run(ToolCall("c1", "echo", {"text": "bonjour"}), timeout=10)

    assert (outcome.content, outcome.is_error) == ("echo: bonjour", False)


def test_mcp_errors_become_messages(demo: McpServer) -> None:
    registry = ToolRegistry(demo.tools())

    failed = registry.run(ToolCall("c1", "fail", {"reason": "panne"}), timeout=10)
    missing = registry.run(ToolCall("c2", "echo", {}), timeout=10)

    assert failed.is_error and "fail" in failed.content  # détail interne masqué par le serveur
    assert missing.is_error  # argument obligatoire absent : refusé par le serveur


def test_unavailable_server_fails_clearly() -> None:
    broken = McpServerConfig(command=sys.executable, args=["-c", "import sys; sys.exit(1)"])

    with (
        pytest.raises(RuntimeError, match="indisponible"),
        McpServer("cassé", broken, startup_timeout=10),
    ):
        pass


def test_config_uses_the_standard_format(tmp_path: Path) -> None:
    path = tmp_path / "mcp.json"
    path.write_text('{"mcpServers": {"fetch": {"command": "uvx", "args": ["mcp-server-fetch"]}}}')

    assert load_mcp_config(path) == {
        "fetch": McpServerConfig(command="uvx", args=["mcp-server-fetch"])
    }


def test_undeclared_permissions_mean_actions(tmp_path: Path) -> None:
    path = tmp_path / "mcp.json"
    path.write_text(
        '{"mcpServers": {"x": {"command": "x"}, "y": {"command": "y", "permissions": []}}}'
    )

    servers = load_mcp_config(path)

    assert servers["x"].permissions == {"actions"}
    assert servers["y"].permissions == set()


def test_only_permitted_servers_are_started(tmp_path: Path) -> None:
    path = tmp_path / "mcp.json"
    crash = ["-c", "import sys; sys.exit(1)"]  # échouerait s'il était démarré
    path.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "demo": {
                        "command": sys.executable,
                        "args": [str(DEMO_SERVER)],
                        "permissions": [],
                    },
                    "unknown": {"command": sys.executable, "args": crash},
                }
            }
        )
    )

    with ExitStack() as stack:
        assembly = assemble(mcp_capabilities(stack, path), Context())
        names = sorted(s.name for s in assembly.registry.specs())

    assert names == ["echo", "fail"]
    assert assembly.refused == ["unknown"]
