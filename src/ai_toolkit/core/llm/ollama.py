"""Adaptateur Ollama (API HTTP `/api/chat`) : sortie JSON structurée et appel d'outils."""

import json
import uuid
from collections.abc import Sequence
from typing import Any

import httpx

from ai_toolkit.core.llm.http import ProviderError, post_json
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
        think_with_tools: bool = True,
        num_gpu: int | None = None,
        num_thread: int | None = None,
    ) -> None:
        self._model = model
        # qwen3 + appel d'outils : avec think=False, Ollama 0.32 renvoie une réponse vide.
        self._think_with_tools = think_with_tools
        self._retry_delay = retry_delay
        self._options: dict[str, Any] = {"temperature": 0}
        if num_ctx is not None:
            self._options["num_ctx"] = num_ctx  # taille du contexte : à régler selon la VRAM
        # Répartition du calcul : couches sur la carte graphique (le reste en RAM, sur le
        # processeur) et nombre de cœurs du processeur. Absent : Ollama choisit seul.
        if num_gpu is not None:
            self._options["num_gpu"] = num_gpu
        if num_thread is not None:
            self._options["num_thread"] = num_thread
        # Connexion courte (serveur injoignable : on le sait en 5 s), lecture longue (génération).
        self._client = httpx.Client(
            base_url=base_url, timeout=httpx.Timeout(timeout, connect=5.0), transport=transport
        )

    def _post(self, payload: dict[str, Any], *, think: bool = False) -> Any:
        base = {"model": self._model, "stream": False, "think": think, "options": self._options}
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
        data = self._post(payload, think=self._think_with_tools)
        message = data["message"]
        tokens_in = int(data.get("prompt_eval_count", 0))
        tokens_out = int(data.get("eval_count", 0))
        if _answered_only_in_thinking(message):
            # qwen3.5 : il écrit parfois sa réponse finale dans la réflexion, texte vide.
            # On redemande une fois, sans réflexion ni outils : il doit répondre en texte.
            # (La réflexion n'est jamais montrée : elle peut contenir n'importe quoi.)
            payload.pop("tools", None)
            data = self._post(payload, think=False)
            message = data["message"]
            tokens_in += int(data.get("prompt_eval_count", 0))
            tokens_out += int(data.get("eval_count", 0))
        calls = tuple(
            ToolCall(
                id=str(call.get("id") or f"call_{uuid.uuid4().hex[:8]}"),
                name=str(call["function"]["name"]),
                arguments=_arguments(call["function"].get("arguments")),
            )
            for call in message.get("tool_calls") or []
        )
        content = message.get("content") or ""
        if not content and not calls:
            raise ProviderError(
                f"Réponse vide de {self._model} ({data.get('eval_count', 0)} tokens générés) : "
                "ni texte ni appel d'outil. Essayer avec le mode réflexion (think) activé."
            )
        return LLMReply(
            AgentMessage("assistant", content, tool_calls=calls),
            input_tokens=tokens_in,  # les deux appels comptent dans le budget de tokens
            output_tokens=tokens_out,
        )


def _answered_only_in_thinking(message: dict[str, Any]) -> bool:
    return (
        not (message.get("content") or "").strip()
        and not message.get("tool_calls")
        and bool((message.get("thinking") or "").strip())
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
