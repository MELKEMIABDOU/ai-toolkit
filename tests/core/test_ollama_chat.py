import json
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from ai_toolkit.core.llm.config import build_agent_llm, build_llm
from ai_toolkit.core.llm.http import ProviderError
from ai_toolkit.core.llm.ollama import OllamaChat
from ai_toolkit.core.ports.agent import AgentMessage, ToolCall, ToolSpec
from ai_toolkit.core.ports.llm import Message


def test_request_sent_to_ollama() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert body["format"] == {"type": "object"}
        assert body["stream"] is False
        assert body["think"] is False  # extraction : pas de réflexion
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


def test_tools_and_tool_messages_are_sent_in_ollama_format() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "ok"}})

    chat = OllamaChat(
        "http://test", "qwen3:8b", transport=httpx.MockTransport(handler), num_ctx=4096
    )
    history = [
        AgentMessage("user", "2+2 ?"),
        AgentMessage(
            "assistant", tool_calls=(ToolCall("c1", "calculator", {"expression": "2+2"}),)
        ),
        AgentMessage("tool", "4", tool_call_id="c1", name="calculator"),
    ]

    chat.reply(history, [ToolSpec("calculator", "Calcule", {"type": "object"})])

    assert seen["tools"][0]["function"]["name"] == "calculator"
    assert seen["messages"][1]["tool_calls"][0]["function"]["arguments"] == {"expression": "2+2"}
    assert seen["messages"][2] == {"role": "tool", "content": "4", "tool_name": "calculator"}
    assert seen["options"]["num_ctx"] == 4096
    assert seen["think"] is True  # appel d'outils : réflexion activée par défaut
    assert "format" not in seen


@pytest.mark.parametrize("arguments", [{"expression": "2+2"}, '{"expression": "2+2"}'])
def test_tool_calls_and_tokens_are_read_from_the_response(arguments: object) -> None:
    response = {
        "message": {
            "content": "",
            "tool_calls": [{"function": {"name": "calculator", "arguments": arguments}}],
        },
        "prompt_eval_count": 120,
        "eval_count": 15,
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=response))

    reply = OllamaChat("http://test", "m", transport=transport).reply([], [])

    (call,) = reply.message.tool_calls
    assert (call.name, call.arguments) == ("calculator", {"expression": "2+2"})
    assert (reply.input_tokens, reply.output_tokens) == (120, 15)


def test_unreadable_arguments_are_passed_on_for_the_registry_to_reject() -> None:
    response = {"message": {"tool_calls": [{"function": {"name": "x", "arguments": "{oops"}}]}}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=response))

    reply = OllamaChat("http://test", "m", transport=transport).reply([], [])

    assert reply.message.tool_calls[0].arguments == {"_raw": "{oops"}


@pytest.mark.integration
def test_real_ollama_calls_the_calculator() -> None:
    """Vrai appel : le modèle doit choisir la calculatrice (`uv run pytest -m integration`)."""
    reply = build_agent_llm().reply(
        [AgentMessage("user", "Combien font 1234,5 fois 17,5 ? Utilise l'outil.")],
        [ToolSpec("calculator", "Calcule une expression arithmétique.", CALC_SCHEMA)],
    )

    assert [c.name for c in reply.message.tool_calls] == ["calculator"]


CALC_SCHEMA = {
    "type": "object",
    "properties": {"expression": {"type": "string"}},
    "required": ["expression"],
}


def test_empty_reply_is_an_error_not_a_silent_blank_answer() -> None:
    response = {"message": {"role": "assistant", "content": ""}, "eval_count": 37}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=response))

    with pytest.raises(ProviderError, match="Réponse vide"):
        OllamaChat("http://test", "m", transport=transport).reply([], [])


def test_answer_left_in_thinking_is_asked_again_without_thinking_nor_tools() -> None:
    sent: list[dict[str, Any]] = []
    replies = [
        {
            "message": {"role": "assistant", "content": "", "thinking": "Total : 209,76 €."},
            "eval_count": 16,
        },
        {"message": {"role": "assistant", "content": "Le total est 209,76 €."}, "eval_count": 9},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=replies.pop(0))

    chat = OllamaChat("http://test", "qwen3.5:4b", transport=httpx.MockTransport(handler))
    tool = ToolSpec("calculator", "Calcule.", {"type": "object", "properties": {}})

    reply = chat.reply([AgentMessage("user", "Total ?")], [tool])

    assert reply.message.content == "Le total est 209,76 €."
    assert reply.output_tokens == 25
    assert sent[0]["think"] is True and "tools" in sent[0]
    assert sent[1]["think"] is False and "tools" not in sent[1]


def test_thinking_only_twice_is_still_an_error() -> None:
    response = {"message": {"role": "assistant", "content": "", "thinking": "hmm"}}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=response))
    chat = OllamaChat("http://test", "qwen3.5:4b", transport=transport)

    with pytest.raises(ProviderError, match="Réponse vide"):
        chat.reply([AgentMessage("user", "?")], [])


def test_gpu_layers_and_threads_are_sent_only_when_set() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content)["options"])
        return httpx.Response(200, json={"message": {"content": "ok"}})

    transport = httpx.MockTransport(handler)
    OllamaChat("http://test", "m", transport=transport).reply([], [])
    OllamaChat("http://test", "m", transport=transport, num_gpu=16, num_thread=4).reply([], [])

    assert "num_gpu" not in seen[0] and "num_thread" not in seen[0]
    assert seen[1]["num_gpu"] == 16 and seen[1]["num_thread"] == 4
