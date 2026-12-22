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
    # Schéma JSON montré au modèle à la place de celui d'`args_model` (outils MCP) ; une fonction
    # si le schéma dépend de ce qui a déjà été lu.
    input_schema: dict[str, Any] | Callable[[], dict[str, Any]] | None = None
    max_uses: int | None = None  # appels au maximum par requête (None : pas de limite)
    max_output_chars: int | None = None  # taille maximale du résultat (None : celle du registre)


def split_parts(text: str, size: int) -> list[str]:
    """Découpe un texte en parties de `size` caractères au plus, sans rien perdre.

    La coupure se fait à une fin de ligne si possible, pour ne pas couper un nombre en deux.
    """
    parts, start = [], 0
    while len(text) - start > size:
        newline = text.rfind("\n", start + size // 2, start + size)
        end = newline + 1 if newline != -1 else start + size
        parts.append(text[start:end])
        start = end
    return [*parts, text[start:]]


def text_part(name: str, text: str, part: int, size: int) -> str:
    """Une partie d'un fichier, avec un en-tête qui dit au modèle s'il reste une suite."""
    parts = split_parts(text, size)
    if part > len(parts):
        raise ValueError(f"Partie {part} inexistante : le document a {len(parts)} partie(s).")
    header = f"[{name} : partie {part} sur {len(parts)}]"
    if part < len(parts):
        header += f" (pour la suite : part={part + 1})"
    return f"{header}\n{parts[part - 1]}"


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
        def schema(tool: Tool) -> dict[str, Any]:
            given = tool.input_schema() if callable(tool.input_schema) else tool.input_schema
            return given or tool.args_model.model_json_schema()

        return [ToolSpec(t.name, t.description, schema(t)) for t in self._tools.values()]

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

        limit = tool.max_output_chars or self._max_output_chars
        if len(output) > limit:
            output = output[:limit] + "\n[… résultat tronqué]"
        return ToolOutcome(output, False)
