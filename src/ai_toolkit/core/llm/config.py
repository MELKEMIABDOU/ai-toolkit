"""Configuration (variables d'environnement ou `.env`) et construction du LLM."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_toolkit.core.llm.gemini import GeminiChat
from ai_toolkit.core.llm.ollama import OllamaChat
from ai_toolkit.core.llm.retry import JsonRetryLLM
from ai_toolkit.core.ports.agent import ToolCallingLLM
from ai_toolkit.core.ports.llm import ChatBackend, StructuredLLM


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: Literal["ollama", "gemini"] = "ollama"
    llm_max_attempts: int = 2
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"  # extraction (étape 1 : 98 %)
    # Chef de l'agent : qwen3:8b ne rend aucun appel d'outil sous Ollama 0.32 (0/4), qwen3:4b 4/4.
    ollama_agent_model: str = "qwen3:4b"
    ollama_num_ctx: int = 8192
    ollama_agent_think: bool = True
    # Contrôle de la charge : couches sur la carte graphique (0 = tout sur le processeur) et
    # cœurs du processeur. None : Ollama décide (tout sur la carte si le modèle y tient).
    ollama_num_gpu: int | None = None
    ollama_num_thread: int | None = None
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash"


def build_llm(settings: LLMSettings | None = None) -> StructuredLLM:
    settings = settings or LLMSettings()
    backend: ChatBackend
    if settings.llm_provider == "gemini":
        if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
            raise ValueError("GEMINI_API_KEY manquante (voir .env.example)")
        backend = GeminiChat(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    else:
        backend = _ollama(settings, settings.ollama_model)
    return JsonRetryLLM(backend, settings.llm_max_attempts)


def build_agent_llm(settings: LLMSettings | None = None) -> ToolCallingLLM:
    """LLM « chef » pour la boucle d'agent (appel d'outils natif)."""
    settings = settings or LLMSettings()
    if settings.llm_provider == "gemini":
        raise NotImplementedError("Appel d'outils avec Gemini : pas encore disponible.")
    return _ollama(settings, settings.ollama_agent_model)


def _ollama(settings: LLMSettings, model: str) -> OllamaChat:
    return OllamaChat(
        settings.ollama_base_url,
        model,
        num_ctx=settings.ollama_num_ctx,
        think_with_tools=settings.ollama_agent_think,
        num_gpu=settings.ollama_num_gpu,
        num_thread=settings.ollama_num_thread,
    )
