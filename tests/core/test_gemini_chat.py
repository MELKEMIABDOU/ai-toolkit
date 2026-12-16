import json

import httpx
import pytest
from pydantic import BaseModel

from ai_toolkit.core.llm.config import LLMSettings, build_llm
from ai_toolkit.core.llm.gemini import GeminiChat
from ai_toolkit.core.ports.llm import Message


def test_request_sent_to_gemini() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path.endswith("/models/gemini-test:generateContent")
        assert request.headers["x-goog-api-key"] == "cle-test"
        assert body["systemInstruction"]["parts"][0]["text"] == "sys"
        assert [c["role"] for c in body["contents"]] == ["user", "model"]
        assert body["generationConfig"]["responseJsonSchema"] == {"type": "object"}
        reply = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}
        return httpx.Response(200, json=reply)

    chat = GeminiChat("cle-test", "gemini-test", transport=httpx.MockTransport(handler))
    messages = [Message("system", "sys"), Message("user", "q"), Message("assistant", "r")]

    assert chat.chat(messages, {"type": "object"}) == "{}"


def test_missing_api_key_is_a_clear_error() -> None:
    settings = LLMSettings(llm_provider="gemini", gemini_api_key=None)

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        build_llm(settings)


class Capital(BaseModel):
    city: str


@pytest.mark.integration
def test_real_gemini() -> None:
    """Vrai appel à Gemini (clé dans `.env`) : `uv run pytest -m integration`."""
    settings = LLMSettings(llm_provider="gemini")
    if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
        pytest.skip("GEMINI_API_KEY absente")

    result = build_llm(settings).generate_json(
        "Réponds en JSON.", "Capitale de la France ?", Capital
    )

    assert result.city.lower() == "paris"
