"""Adaptateur Ollama (API HTTP `/api/chat`)."""

from collections.abc import Sequence
from typing import Any

import httpx

from ai_toolkit.core.llm.http import post_json
from ai_toolkit.core.ports.llm import Message


class OllamaChat:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        retry_delay: float = 1.0,
    ) -> None:
        self._model = model
        self._retry_delay = retry_delay
        self._client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def chat(self, messages: Sequence[Message], json_schema: dict[str, Any]) -> str:
        data = post_json(
            self._client,
            "/api/chat",
            {
                "model": self._model,
                "messages": [{"role": m.role, "content": m.content} for m in messages],
                "format": json_schema,
                "stream": False,
                "think": False,
                "options": {"temperature": 0},
            },
            retry_delay=self._retry_delay,
        )
        return str(data["message"]["content"])
