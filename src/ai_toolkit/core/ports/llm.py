"""Port LLM : ce que le reste du code attend d'un modèle de langage."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


class ChatBackend(Protocol):
    """Un fournisseur : envoie des messages, renvoie le texte brut du modèle."""

    def chat(self, messages: Sequence[Message], json_schema: dict[str, Any]) -> str: ...


class StructuredLLM(Protocol):
    """Renvoie un objet validé, conforme au schéma Pydantic demandé."""

    def generate_json[T: BaseModel](self, system: str, prompt: str, schema: type[T]) -> T: ...
