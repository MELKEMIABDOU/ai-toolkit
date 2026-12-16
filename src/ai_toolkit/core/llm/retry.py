"""Validation Pydantic + nouvel essai si la réponse du modèle est invalide."""

from pydantic import BaseModel, ValidationError

from ai_toolkit.core.ports.llm import ChatBackend, Message


class StructuredOutputError(Exception):
    """Aucune réponse valide après tous les essais."""


class JsonRetryLLM:
    """`StructuredLLM` construit sur un `ChatBackend`.

    Si la réponse est invalide, l'erreur est renvoyée au modèle pour qu'il corrige.
    """

    def __init__(self, backend: ChatBackend, max_attempts: int = 2) -> None:
        self._backend = backend
        self._max_attempts = max_attempts

    def generate_json[T: BaseModel](self, system: str, prompt: str, schema: type[T]) -> T:
        messages = [Message("system", system), Message("user", prompt)]
        error = ""
        for _ in range(self._max_attempts):
            raw = self._backend.chat(messages, schema.model_json_schema())
            try:
                return schema.model_validate_json(raw)
            except ValidationError as exc:
                error = str(exc)
                messages += [
                    Message("assistant", raw),
                    Message("user", f"Réponse invalide :\n{error}\nRéponds avec un JSON valide."),
                ]
        raise StructuredOutputError(f"Échec après {self._max_attempts} essais : {error}")
