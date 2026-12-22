"""API HTTP de l'agent : `uv run uvicorn ai_toolkit.api.app:build_app --factory`."""

import mimetypes
import re
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from ai_toolkit.core.llm.config import build_agent_llm
from ai_toolkit.core.llm.http import ProviderError
from ai_toolkit.core.ports.agent import AgentMessage, ToolCallingLLM
from ai_toolkit.harness.capabilities import (
    BUILTIN,
    PRIVATE_ALLOWED,
    Assembly,
    Capability,
    Context,
    assemble,
    web_from_settings,
)
from ai_toolkit.harness.journal import JsonlJournal
from ai_toolkit.harness.loop import recent_history, run_agent
from ai_toolkit.harness.tools import ToolRegistry
from ai_toolkit.harness.web import with_sources

MAX_CHARS = 4000  # une requête trop longue est refusée avant d'arriver au modèle
MAX_FILES = 5
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 Mo par fichier
NO_NETWORK_NOTE = (
    "\n\nRecherche web coupée : la conversation contient des fichiers privés. Si la question "
    "demande une information d'Internet, dis à l'utilisateur d'ouvrir une nouvelle conversation "
    "sans fichier."
)


class Turn(BaseModel):
    role: Literal["user", "assistant"]  # jamais "system" : le client ne change pas les règles
    content: str = Field(max_length=MAX_CHARS)


History = Annotated[list[Turn], Field(max_length=20)]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_CHARS)
    history: History = []
    # À mettre à true si l'historique parle de fichiers joints : l'API ne garde pas la conversation,
    # elle ne peut pas le savoir seule.
    private: bool = False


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
    forgotten: int = 0  # anciens messages non donnés au modèle, faute de place


def safe_name(name: str | None, index: int) -> str:
    """Nom de fichier sans dossier ni caractère spécial : « ../../a b.txt » devient « a_b.txt »."""
    cleaned = re.sub(r"[^\w.-]", "_", Path(name or "").name).strip("._")[:100]
    return cleaned or f"fichier-{index}"


def save_uploads(files: list[UploadFile], folder: Path, assembly: Assembly) -> list[str]:
    """Enregistre les fichiers dans `folder` ; une ligne par fichier : type, taille, outil."""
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
        # Le type annoncé par le client n'est qu'une indication : on préfère celui de l'extension.
        kind = mimetypes.guess_type(name)[0] or upload.content_type or "application/octet-stream"
        readers = assembly.tools_for(kind)
        how = (
            f"lire avec {', '.join(readers)}"
            if readers
            else "aucun outil ne sait lire ce type : dis-le à l'utilisateur"
        )
        lines.append(f"- {name} ({kind}, {len(data)} octets) : {how}")
    return lines


def create_app(
    llm: ToolCallingLLM,
    capabilities: Sequence[Capability] = BUILTIN,
    journal: JsonlJournal | None = None,
) -> FastAPI:
    app = FastAPI(title="ai-toolkit")

    def answer(message: str, history: list[Turn], registry: ToolRegistry) -> ChatResponse:
        turns = recent_history([AgentMessage(turn.role, turn.content) for turn in history])
        start = time.perf_counter()
        try:
            result = run_agent(llm, registry, message, history=turns, journal=journal)
        except ProviderError as exc:
            # Le détail reste dans les journaux du serveur, pas dans la réponse au client.
            raise HTTPException(502, "Le modèle n'a pas répondu, réessayez.") from exc
        return ChatResponse(
            answer=with_sources(result.answer, result.messages),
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
            forgotten=len(history) - len(turns),
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/chat")
    def chat(request: ChatRequest) -> ChatResponse:
        # `def` et pas `async def` : FastAPI lance cet appel bloquant dans un fil à part.
        if not request.private:
            registry = assemble(capabilities, Context()).registry
            return answer(request.message, request.history, registry)
        assembly = assemble(capabilities, Context(), PRIVATE_ALLOWED)
        note = NO_NETWORK_NOTE if assembly.refused else ""
        return answer(request.message + note, request.history, assembly.registry)

    @app.post("/chat/files")
    def chat_with_files(
        message: Annotated[str, Form(min_length=1, max_length=MAX_CHARS)],
        files: Annotated[list[UploadFile], File()],
        history: Annotated[str, Form()] = "[]",
    ) -> ChatResponse:
        """Comme `/chat`, avec des fichiers joints de n'importe quel type, et sans réseau."""
        try:
            turns = TypeAdapter(History).validate_json(history)
        except ValidationError as exc:
            raise HTTPException(422, "Historique invalide.") from exc
        # Un dossier par requête, supprimé à la fin, même en cas d'erreur.
        with tempfile.TemporaryDirectory(prefix="ai-toolkit-") as tmp:
            folder = Path(tmp)
            assembly = assemble(capabilities, Context(files_dir=folder), PRIVATE_ALLOWED)
            lines = save_uploads(files, folder, assembly)
            note = "\n\nFichiers joints (dans ton dossier de travail) :\n" + "\n".join(lines)
            note += NO_NETWORK_NOTE if assembly.refused else ""
            return answer(message + note, turns, assembly.registry)

    return app


def build_app() -> FastAPI:
    """L'application réelle : le chef d'Ollama, les capacités intégrées, `logs/api.jsonl`."""
    web = web_from_settings()  # la recherche web, si BRAVE_API_KEY est configurée
    capabilities = [*BUILTIN, web] if web else list(BUILTIN)
    return create_app(build_agent_llm(), capabilities, JsonlJournal(Path("logs/api.jsonl")))
