"""Adaptateur Gemini (API REST `generateContent`), sans SDK supplémentaire."""

from collections.abc import Sequence
from typing import Any

import httpx

from ai_toolkit.core.llm.http import post_json
from ai_toolkit.core.ports.llm import Message

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiChat:
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        retry_delay: float = 1.0,
    ) -> None:
        self._model = model
        self._retry_delay = retry_delay
        self._client = httpx.Client(
            base_url=GEMINI_URL,
            headers={"x-goog-api-key": api_key},
            timeout=timeout,
            transport=transport,
        )

    def chat(self, messages: Sequence[Message], json_schema: dict[str, Any]) -> str:
        system = "\n".join(m.content for m in messages if m.role == "system")
        contents = [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in messages
            if m.role != "system"
        ]
        data = post_json(
            self._client,
            f"/models/{self._model}:generateContent",
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": contents,
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseJsonSchema": json_schema,
                    "temperature": 0,
                },
            },
            retry_delay=self._retry_delay,
        )
        return str(data["candidates"][0]["content"]["parts"][0]["text"])
