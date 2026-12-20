"""API HTTP de l'agent : `uv run uvicorn ai_toolkit.api.app:build_app --factory`."""

import re
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from ai_toolkit.core.llm.config import build_agent_llm
from ai_toolkit.core.llm.http import ProviderError
from ai_toolkit.core.ports.agent import AgentMessage, ToolCallingLLM
from ai_toolkit.harness.chat import build_registry
from ai_toolkit.harness.journal import JsonlJournal
from ai_toolkit.harness.loop import run_agent
from ai_toolkit.harness.tools import ToolRegistry

MAX_CHARS = 4000  # une requête trop longue est refusée avant d'arriver au modèle
MAX_FILES = 5
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 Mo par fichier

# Reçoit le dossier des fichiers joints (ou None) et renvoie les outils de la requête.
RegistryFactory = Callable[[Path | None], ToolRegistry]


class Turn(BaseModel):
    role: Literal["user", "assistant"]  # jamais "system" : le client ne change pas les règles
    content: str = Field(max_length=MAX_CHARS)


History = Annotated[list[Turn], Field(max_length=20)]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_CHARS)
    history: History = []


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


def safe_name(name: str | None, index: int) -> str:
    """Nom de fichier sans dossier ni caractère spécial : « ../../a b.txt » devient « a_b.txt »."""
    cleaned = re.sub(r"[^\w.-]", "_", Path(name or "").name).strip("._")[:100]
    return cleaned or f"fichier-{index}"


def save_uploads(files: list[UploadFile], folder: Path) -> list[str]:
    """Enregistre les fichiers dans `folder` et renvoie une ligne de description par fichier."""
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"Au plus {MAX_FILES} fichiers par requête.")
    lines = []
    for index, upload in enumerate(files, start=1):
        data = upload.file.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, f"Fichier trop gros (maximum {MAX_FILE_BYTES // 2**20} Mo).")
        name = safe_name(upload.filename, index)
        if (folder / name).exists():
            name = f"{index}-{name}"
        (folder / name).write_bytes(data)
        kind = upload.content_type or "type inconnu"
        lines.append(f"- {name} ({kind}, {len(data)} octets)")
    return lines


def create_app(
    llm: ToolCallingLLM,
    make_registry: RegistryFactory = build_registry,
    journal: JsonlJournal | None = None,
) -> FastAPI:
    app = FastAPI(title="ai-toolkit")

    def answer(message: str, history: list[Turn], files_dir: Path | None) -> ChatResponse:
        turns = [AgentMessage(turn.role, turn.content) for turn in history]
        registry = make_registry(files_dir)
        start = time.perf_counter()
        try:
            result = run_agent(llm, registry, message, history=turns, journal=journal)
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

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/chat")
    def chat(request: ChatRequest) -> ChatResponse:
        # `def` et pas `async def` : FastAPI lance cet appel bloquant dans un fil à part.
        return answer(request.message, request.history, None)

    @app.post("/chat/files")
    def chat_with_files(
        message: Annotated[str, Form(min_length=1, max_length=MAX_CHARS)],
        files: Annotated[list[UploadFile], File()],
        history: Annotated[str, Form()] = "[]",
    ) -> ChatResponse:
        """Comme `/chat`, avec des fichiers joints de n'importe quel type."""
        try:
            turns = TypeAdapter(History).validate_json(history)
        except ValidationError as exc:
            raise HTTPException(422, "Historique invalide.") from exc
        # Un dossier par requête, supprimé à la fin, même en cas d'erreur.
        with tempfile.TemporaryDirectory(prefix="ai-toolkit-") as tmp:
            folder = Path(tmp)
            lines = save_uploads(files, folder)
            note = "\n\nFichiers joints (dans ton dossier de travail) :\n" + "\n".join(lines)
            return answer(message + note, turns, folder)

    return app


def build_app() -> FastAPI:
    """L'application réelle : le chef d'Ollama, ses outils, le journal `logs/api.jsonl`."""
    return create_app(build_agent_llm(), build_registry, JsonlJournal(Path("logs/api.jsonl")))
