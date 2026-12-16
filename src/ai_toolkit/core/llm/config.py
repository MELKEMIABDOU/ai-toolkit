"""Configuration (variables d'environnement ou `.env`) et construction du LLM."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_toolkit.core.llm.gemini import GeminiChat
from ai_toolkit.core.llm.ollama import OllamaChat
from ai_toolkit.core.llm.retry import JsonRetryLLM
from ai_toolkit.core.ports.llm import ChatBackend, StructuredLLM


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: Literal["ollama", "gemini"] = "ollama"
    llm_max_attempts: int = 2
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"


def build_llm(settings: LLMSettings | None = None) -> StructuredLLM:
    settings = settings or LLMSettings()
    backend: ChatBackend
    if settings.llm_provider == "gemini":
        if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
            raise ValueError("GEMINI_API_KEY manquante (voir .env.example)")
        backend = GeminiChat(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    else:
        backend = OllamaChat(settings.ollama_base_url, settings.ollama_model)
    return JsonRetryLLM(backend, settings.llm_max_attempts)
