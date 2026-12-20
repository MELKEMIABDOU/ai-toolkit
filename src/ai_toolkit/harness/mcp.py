"""Client MCP : les outils d'un serveur MCP deviennent des `Tool` du registre.

Le SDK MCP est asynchrone, la boucle d'agent est synchrone : chaque serveur vit dans une boucle
asyncio sur un thread dédié, et chaque appel d'outil y est envoyé puis attendu.
"""

import asyncio
import contextlib
import json
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from contextlib import ExitStack
from pathlib import Path
from types import TracebackType
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from pydantic import BaseModel, ConfigDict, Field

from ai_toolkit.harness.capabilities import Capability, Context, Permission
from ai_toolkit.harness.tools import Tool


class McpServerConfig(BaseModel):
    """Une entrée de `mcp.json` (même format que Claude Code et Claude Desktop)."""

    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    # Champ propre à ai-toolkit. Un serveur qui ne déclare rien est supposé pouvoir agir
    # (envoyer, modifier, supprimer) : il est donc refusé tant qu'on ne l'a pas déclaré.
    permissions: frozenset[Permission] = frozenset({"actions"})


class McpConfig(BaseModel):
    mcp_servers: dict[str, McpServerConfig] = Field(alias="mcpServers")


def load_mcp_config(path: Path) -> dict[str, McpServerConfig]:
    return McpConfig.model_validate_json(path.read_text(encoding="utf-8")).mcp_servers


class AnyArgs(BaseModel):
    """Les arguments d'un outil MCP sont validés par son serveur, pas ici."""

    model_config = ConfigDict(extra="allow")


class McpToolError(Exception):
    """Le serveur MCP a répondu, mais signale une erreur (`isError`)."""


def result_text(content: Sequence[Any]) -> str:
    parts = []
    for block in content:
        text = getattr(block, "text", None)
        parts.append(text if isinstance(text, str) else f"[contenu {block.type} non affiché]")
    return "\n".join(parts)


class McpServer:
    """Un serveur MCP lancé en sous-processus (stdio), utilisable dans un bloc `with`."""

    def __init__(
        self,
        name: str,
        config: McpServerConfig,
        *,
        startup_timeout: float = 60.0,
        call_timeout: float = 30.0,
    ) -> None:
        self.name = name
        self._params = StdioServerParameters(
            command=config.command, args=config.args, env=config.env or None
        )
        self._startup_timeout = startup_timeout
        self._call_timeout = call_timeout
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._client: Client | None = None
        self._stop: asyncio.Event | None = None
        self._session: Future[None] | None = None
        self._listed: list[Any] = []

    def __enter__(self) -> "McpServer":
        self._thread.start()
        ready = threading.Event()
        self._session = asyncio.run_coroutine_threadsafe(self._serve(ready), self._loop)
        if not ready.wait(self._startup_timeout) or self._client is None:
            with contextlib.suppress(Exception):
                self._session.result(timeout=1)
            error = self._session.exception(timeout=0) if self._session.done() else None
            self.close()
            raise RuntimeError(f"Serveur MCP « {self.name} » indisponible : {error or 'délai'}")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    async def _serve(self, ready: threading.Event) -> None:
        # Ouverture et fermeture dans la même tâche : exigé par anyio, utilisé par le SDK.
        self._stop = asyncio.Event()
        try:
            async with Client(self._params) as client:
                self._listed = list((await client.list_tools()).tools)
                self._client = client
                ready.set()
                await self._stop.wait()
        finally:
            ready.set()  # en cas d'échec au démarrage : ne pas attendre le délai pour rien

    def close(self) -> None:
        if self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        if self._session is not None:
            # Serveur déjà arrêté ou en erreur : on ferme quand même.
            with contextlib.suppress(Exception):
                self._session.result(timeout=10)
        if self._thread.is_alive():
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=5)

    def call(self, tool: str, arguments: Mapping[str, Any]) -> str:
        if self._client is None:
            raise RuntimeError(f"Serveur MCP « {self.name} » non démarré")
        future = asyncio.run_coroutine_threadsafe(
            self._client.call_tool(tool, dict(arguments), read_timeout_seconds=self._call_timeout),
            self._loop,
        )
        result = future.result(timeout=self._call_timeout + 5)
        text = result_text(result.content)
        if result.is_error:
            raise McpToolError(text)
        return text

    def tools(self, prefix: str = "") -> list[Tool]:
        return [self._as_tool(t, prefix) for t in self._listed]

    def _as_tool(self, listed: Any, prefix: str) -> Tool:
        name = listed.name

        def run(args: AnyArgs) -> str:
            return self.call(name, args.model_dump())

        description = listed.description or f"Outil {name} du serveur MCP {self.name}."
        schema = json.loads(json.dumps(listed.input_schema))  # copie détachée du SDK
        return Tool(prefix + name, description, AnyArgs, run, input_schema=schema)


def mcp_capabilities(stack: ExitStack, config_path: Path) -> list[Capability]:
    """Une capacité par serveur de `mcp.json`.

    Un serveur n'est démarré que si sa capacité est assemblée, donc seulement si ses permissions
    sont autorisées ; il s'arrête à la sortie du `ExitStack`.
    """
    return [
        Capability(
            name,
            f"Outils du serveur MCP « {name} ».",
            _start_once(stack, name, config),
            permissions=config.permissions,
        )
        for name, config in load_mcp_config(config_path).items()
    ]


def _start_once(
    stack: ExitStack, name: str, config: McpServerConfig
) -> Callable[[Context], list[Tool]]:
    tools: list[Tool] | None = None
    lock = threading.Lock()  # deux requêtes simultanées ne lancent qu'un seul serveur

    def make_tools(_: Context) -> list[Tool]:
        nonlocal tools
        with lock:
            if tools is None:
                tools = stack.enter_context(McpServer(name, config)).tools()
            return tools

    return make_tools
