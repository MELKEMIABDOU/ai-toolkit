"""API HTTP de l'agent : `uv run uvicorn ai_toolkit.api.app:build_app --factory`."""

import time
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ai_toolkit.core.llm.config import build_agent_llm
from ai_toolkit.core.llm.http import ProviderError
from ai_toolkit.core.ports.agent import AgentMessage, ToolCallingLLM
from ai_toolkit.harness.chat import build_registry
from ai_toolkit.harness.journal import JsonlJournal
from ai_toolkit.harness.loop import run_agent
from ai_toolkit.harness.tools import ToolRegistry

MAX_CHARS = 4000  # une requête trop longue est refusée avant d'arriver au modèle


class Turn(BaseModel):
    role: Literal["user", "assistant"]  # jamais "system" : le client ne change pas les règles
    content: str = Field(max_length=MAX_CHARS)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_CHARS)
    history: list[Turn] = Field(default=[], max_length=20)


class ToolCallOut(BaseModel):
    name: str
    arguments: dict[str, Any]


class ChatResponse(BaseModel):
    answer: str
    stop_reason: str
    steps: int
    input_tokens: int
    output_tokens: int
    seconds: float
    tool_calls: list[ToolCallOut]


def create_app(
    llm: ToolCallingLLM, registry: ToolRegistry, journal: JsonlJournal | None = None
) -> FastAPI:
    app = FastAPI(title="ai-toolkit")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/chat")
    def chat(request: ChatRequest) -> ChatResponse:
        # `def` et pas `async def` : FastAPI lance cet appel bloquant dans un fil à part.
        history = [AgentMessage(turn.role, turn.content) for turn in request.history]
        start = time.perf_counter()
        try:
            result = run_agent(llm, registry, request.message, history=history, journal=journal)
        except ProviderError as exc:
            # Le détail reste dans les journaux du serveur, pas dans la réponse au client.
            raise HTTPException(502, "Le modèle n'a pas répondu, réessayez.") from exc
        return ChatResponse(
            answer=result.answer,
            stop_reason=result.stop_reason,
            steps=result.steps,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            seconds=round(time.perf_counter() - start, 2),
            tool_calls=[
                ToolCallOut(name=call.name, arguments=call.arguments)
                for message in result.messages
                for call in message.tool_calls
            ],
        )

    return app


def build_app() -> FastAPI:
    """L'application réelle : le chef d'Ollama, la calculatrice, le journal `logs/api.jsonl`."""
    return create_app(build_agent_llm(), build_registry(None), JsonlJournal(Path("logs/api.jsonl")))
