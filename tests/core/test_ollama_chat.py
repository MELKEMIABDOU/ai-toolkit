import json

import httpx
import pytest
from pydantic import BaseModel

from ai_toolkit.core.llm.config import build_llm
from ai_toolkit.core.llm.ollama import OllamaChat
from ai_toolkit.core.ports.llm import Message


def test_request_sent_to_ollama() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert body["format"] == {"type": "object"}
        assert body["stream"] is False
        return httpx.Response(200, json={"message": {"content": "{}"}})

    chat = OllamaChat("http://test", "qwen3:8b", transport=httpx.MockTransport(handler))

    assert chat.chat([Message("user", "salut")], {"type": "object"}) == "{}"


class Capital(BaseModel):
    city: str


@pytest.mark.integration
def test_real_ollama() -> None:
    """Vrai appel à Ollama : `uv run pytest -m integration` (jamais en CI)."""
    result = build_llm().generate_json("Réponds en JSON.", "Capitale de la France ?", Capital)

    assert result.city.lower() == "paris"
