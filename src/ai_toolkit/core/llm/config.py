"""Configuration (variables d'environnement ou `.env`) et construction du LLM."""

from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_toolkit.core.llm.ollama import OllamaChat
from ai_toolkit.core.llm.retry import JsonRetryLLM
from ai_toolkit.core.ports.llm import StructuredLLM


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    llm_max_attempts: int = 2


def build_llm(settings: LLMSettings | None = None) -> StructuredLLM:
    settings = settings or LLMSettings()
    backend = OllamaChat(settings.ollama_base_url, settings.ollama_model)
    return JsonRetryLLM(backend, settings.llm_max_attempts)
