from collections.abc import Sequence
from typing import Any

import pytest
from pydantic import BaseModel

from ai_toolkit.core.llm.retry import JsonRetryLLM, StructuredOutputError
from ai_toolkit.core.ports.llm import Message


class Point(BaseModel):
    x: int
    y: int


class FakeChat:
    """LLM factice : renvoie des réponses prévues à l'avance."""

    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls: list[list[Message]] = []

    def chat(self, messages: Sequence[Message], json_schema: dict[str, Any]) -> str:
        self.calls.append(list(messages))
        return self.responses.pop(0)


def test_valid_answer() -> None:
    llm = JsonRetryLLM(FakeChat('{"x": 1, "y": 2}'))

    assert llm.generate_json("", "", Point) == Point(x=1, y=2)


def test_invalid_then_valid_sends_the_error_back() -> None:
    fake = FakeChat("pas du JSON", '{"x": 1, "y": 2}')

    assert JsonRetryLLM(fake).generate_json("", "", Point) == Point(x=1, y=2)
    assert fake.calls[1][-2] == Message("assistant", "pas du JSON")
    assert "invalide" in fake.calls[1][-1].content


def test_two_invalid_answers_raise() -> None:
    with pytest.raises(StructuredOutputError):
        JsonRetryLLM(FakeChat("{}", "{}")).generate_json("", "", Point)
