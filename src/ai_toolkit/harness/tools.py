"""Registre d'outils : description pour le modèle, validation des arguments, exécution bornée."""

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from ai_toolkit.core.ports.agent import ToolCall, ToolSpec


@dataclass(frozen=True)
class Tool:
    name: str
    description: str  # c'est grâce à elle que le modèle choisit l'outil
    args_model: type[BaseModel]
    func: Callable[[Any], str]  # reçoit les arguments validés, renvoie du texte
    input_schema: dict[str, Any] | None = None  # schéma JSON fourni tel quel (outils MCP)
    max_uses: int | None = None  # appels au maximum par requête (None : pas de limite)


@dataclass(frozen=True)
class ToolOutcome:
    content: str
    is_error: bool


class ToolRegistry:
    def __init__(self, tools: Iterable[Tool], max_output_chars: int = 4000) -> None:
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"Outil en double : {tool.name}")
            self._tools[tool.name] = tool
        self._max_output_chars = max_output_chars

    def specs(self) -> list[ToolSpec]:
        return [
            ToolSpec(t.name, t.description, t.input_schema or t.args_model.model_json_schema())
            for t in self._tools.values()
        ]

    def max_uses(self, name: str) -> int | None:
        tool = self._tools.get(name)
        return tool.max_uses if tool else None

    def run(self, call: ToolCall, timeout: float) -> ToolOutcome:
        """N'échoue jamais : toute erreur devient un message que le modèle peut lire et corriger."""
        tool = self._tools.get(call.name)
        if tool is None:
            known = ", ".join(self._tools) or "aucun"
            return ToolOutcome(f"Outil inconnu : {call.name}. Outils disponibles : {known}.", True)
        try:
            args = tool.args_model.model_validate(call.arguments)
        except ValidationError as exc:
            return ToolOutcome(f"Arguments invalides pour {call.name} : {exc}", True)

        executor = ThreadPoolExecutor(max_workers=1)
        try:
            output = executor.submit(tool.func, args).result(timeout=timeout)
        except FutureTimeout:
            return ToolOutcome(f"{call.name} a dépassé le délai de {timeout:g} s.", True)
        except Exception as exc:
            return ToolOutcome(f"Erreur de {call.name} : {type(exc).__name__}: {exc}", True)
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        if len(output) > self._max_output_chars:
            output = output[: self._max_output_chars] + "\n[… résultat tronqué]"
        return ToolOutcome(output, False)
