"""Adaptateur Ollama (API HTTP `/api/chat`) : sortie JSON structurée et appel d'outils."""

import json
import uuid
from collections.abc import Sequence
from typing import Any

import httpx

from ai_toolkit.core.llm.http import post_json
from ai_toolkit.core.ports.agent import AgentMessage, LLMReply, ToolCall, ToolSpec
from ai_toolkit.core.ports.llm import Message


class OllamaChat:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        retry_delay: float = 1.0,
        num_ctx: int | None = None,
    ) -> None:
        self._model = model
        self._retry_delay = retry_delay
        self._options: dict[str, Any] = {"temperature": 0}
        if num_ctx is not None:
            self._options["num_ctx"] = num_ctx  # taille du contexte : à régler selon la VRAM
        self._client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def _post(self, payload: dict[str, Any]) -> Any:
        base = {"model": self._model, "stream": False, "think": False, "options": self._options}
        return post_json(self._client, "/api/chat", base | payload, retry_delay=self._retry_delay)

    def chat(self, messages: Sequence[Message], json_schema: dict[str, Any]) -> str:
        """Port `ChatBackend` : réponse contrainte par un schéma JSON."""
        data = self._post(
            {
                "messages": [{"role": m.role, "content": m.content} for m in messages],
                "format": json_schema,
            }
        )
        return str(data["message"]["content"])

    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply:
        """Port `ToolCallingLLM` : le modèle répond par du texte ou par des appels d'outils."""
        payload: dict[str, Any] = {"messages": [_to_ollama(m) for m in messages]}
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        data = self._post(payload)
        message = data["message"]
        calls = tuple(
            ToolCall(
                id=str(call.get("id") or f"call_{uuid.uuid4().hex[:8]}"),
                name=str(call["function"]["name"]),
                arguments=_arguments(call["function"].get("arguments")),
            )
            for call in message.get("tool_calls") or []
        )
        return LLMReply(
            AgentMessage("assistant", message.get("content") or "", tool_calls=calls),
            input_tokens=int(data.get("prompt_eval_count", 0)),
            output_tokens=int(data.get("eval_count", 0)),
        )


def _to_ollama(message: AgentMessage) -> dict[str, Any]:
    data: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.tool_calls:
        data["tool_calls"] = [
            {"function": {"name": c.name, "arguments": c.arguments}} for c in message.tool_calls
        ]
    if message.role == "tool" and message.name:
        data["tool_name"] = message.name
    return data


def _arguments(raw: Any) -> dict[str, Any]:
    """Ollama renvoie un objet JSON ; certains modèles renvoient une chaîne : on la décode.

    Si c'est illisible, on la transmet telle quelle : la validation du registre renverra
    « Arguments invalides » au modèle, qui pourra corriger son appel.
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            return {"_raw": raw}
    return raw if isinstance(raw, dict) else {"_raw": raw}
