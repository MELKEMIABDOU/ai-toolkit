"""Interface de test, sur ce PC uniquement : `uv run python -m ai_toolkit.ui.app`.

L'interface passe par la vraie API (`/chat`, `/chat/files`) : on teste ce qui sera livré.
"""

import json
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ai_toolkit.api.app import MAX_CHARS, MAX_FILE_BYTES, build_app
from ai_toolkit.core.llm.config import LLMSettings

# À régler avant d'importer Gradio : aucune statistique envoyée (Gradio, puis Hugging Face).
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
import gradio as gr

HOST = "127.0.0.1"  # jamais 0.0.0.0 : l'API n'a pas encore de clé d'accès
PORT = 7860
HISTORY_TURNS = 20  # la limite de l'API
# Le navigateur refuse tout chargement externe. Sans cela, une image cachée dans une réponse
# (![](https://pirate/?q=secret)) enverrait des données à l'extérieur.
CSP = "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; frame-ancestors 'self'"


def text_of(content: Any) -> str:
    """Le texte d'un message Gradio : une chaîne, un bloc, ou une liste des deux."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(filter(None, map(text_of, content)))
    return str(content["text"]) if content.get("type") == "text" else ""  # fichier : ignoré


def has_file(content: Any) -> bool:
    """Vrai si un message Gradio contient un fichier joint."""
    if isinstance(content, list):
        return any(map(has_file, content))
    return isinstance(content, dict) and (content.get("type") == "file" or "path" in content)


def api_history(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Questions et réponses seulement : ni fichiers, ni détails des outils, ni erreurs."""
    turns = []
    for message in messages:
        text = text_of(message["content"])
        if text and not (message.get("metadata") or {}).get("title"):
            turns.append({"role": message["role"], "content": text[:MAX_CHARS]})
    return turns[-HISTORY_TURNS:]


def details(body: dict[str, Any]) -> gr.ChatMessage:
    """Le bloc repliable : outils appelés, arguments, tokens et durée."""
    calls = [
        f"{call['name']}({json.dumps(call['arguments'], ensure_ascii=False)})"
        for call in body["tool_calls"]
    ]
    summary = (
        f"{body['steps']} tours, {body['input_tokens']}+{body['output_tokens']} tokens, "
        f"arrêt : {body['stop_reason']}"
    )
    if body["forgotten"]:
        summary += (
            f"\n{body['forgotten']} ancien(s) message(s) oublié(s) : conversation trop longue"
        )
    names = ", ".join(call["name"] for call in body["tool_calls"]) or "aucun"
    return gr.ChatMessage(
        role="assistant",
        content="```text\n" + "\n".join([*calls, summary]).replace("```", "'''") + "\n```",
        metadata={"title": f"Outils : {names} ({body['seconds']} s)", "status": "done"},
    )


def failure(text: str) -> list[gr.ChatMessage]:
    return [gr.ChatMessage(role="assistant", content=text, metadata={"title": "Erreur"})]


def ask(
    client: httpx.Client, message: dict[str, Any], messages: list[dict[str, Any]]
) -> list[gr.ChatMessage]:
    """Envoie la question à l'API et met en forme la réponse."""
    files = [Path(name) for name in message.get("files") or []]
    question = (message.get("text") or "").strip() or ("Résume ce fichier." if files else "")
    if not question:
        return failure("Écrivez une question.")
    history = api_history(messages)
    try:
        if files:
            response = client.post(
                "/chat/files",
                data={"message": question, "history": json.dumps(history)},
                files=[("files", (path.name, path.read_bytes())) for path in files],
            )
        else:
            # Une réponse précédente peut citer un fichier joint : le web reste coupé.
            private = any(has_file(m["content"]) for m in messages)
            response = client.post(
                "/chat", json={"message": question, "history": history, "private": private}
            )
    except httpx.HTTPError as exc:
        return failure(f"L'API ne répond pas ({type(exc).__name__}).")
    if response.is_error:
        detail = response.json().get("detail") if "json" in response.headers["content-type"] else ""
        return failure(detail if isinstance(detail, str) and detail else "Requête refusée.")
    body = response.json()
    return [details(body), gr.ChatMessage(role="assistant", content=body["answer"])]


def build_ui(client: httpx.Client, model: str) -> gr.Blocks:
    def respond(message: dict[str, Any], history: list[dict[str, Any]]) -> list[gr.ChatMessage]:
        return ask(client, message, history)

    ui: gr.Blocks = gr.ChatInterface(
        respond,
        multimodal=True,
        # Sans le bouton « partager », qui publie la conversation chez Hugging Face.
        chatbot=gr.Chatbot(label="Conversation", height=560, buttons=["copy", "copy_all"]),
        textbox=gr.MultimodalTextbox(file_count="multiple", placeholder="Votre question…"),
        title="ai-toolkit : test local",
        description=(
            f"Modèle : {model}. Un fichier joint n'est lisible que pour la question où il est "
            "joint : joignez-le de nouveau pour une question de suivi. Dès qu'un fichier est "
            "joint, la recherche web est coupée pour toute la conversation."
        ),
        api_visibility="private",
        concurrency_limit=1,  # une question à la fois : ménage le GPU
    )
    return ui


def mount_ui(api: FastAPI, client: httpx.Client, model: str) -> FastAPI:
    """L'API et l'interface dans un seul serveur, fermé aux autres noms de domaine."""

    @api.middleware("http")
    async def block_external_content(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        return response

    api.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])
    app: FastAPI = gr.mount_gradio_app(
        api,
        build_ui(client, model),
        path="/ui",
        max_file_size=MAX_FILE_BYTES,
        ssr_mode=False,
        theme=gr.themes.Default(font=["system-ui", "sans-serif"], font_mono=["monospace"]),
    )
    return app


def main() -> None:
    # Le modèle local peut être lent ; `trust_env=False` : jamais par un proxy.
    client = httpx.Client(base_url=f"http://{HOST}:{PORT}", timeout=600, trust_env=False)
    app = mount_ui(build_app(), client, LLMSettings().ollama_agent_model)
    print(f"Interface : http://localhost:{PORT}/ui (Ctrl+C pour arrêter)")
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
