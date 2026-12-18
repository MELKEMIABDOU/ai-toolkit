"""Port « LLM qui appelle des outils » : ce que la boucle d'agent attend d'un modèle."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class AgentMessage:
    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None  # pour role="tool" : à quel appel il répond
    name: str | None = None  # pour role="tool" : le nom de l'outil


@dataclass(frozen=True)
class ToolSpec:
    """Ce que le modèle voit d'un outil : nom, description, schéma JSON des arguments."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class LLMReply:
    message: AgentMessage  # role="assistant" : du texte, ou des appels d'outils
    input_tokens: int = 0
    output_tokens: int = 0


class ToolCallingLLM(Protocol):
    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply: ...
