from pathlib import Path

import pytest

from ai_toolkit.core.llm.config import LLMSettings, build_agent_llm


def test_environment_variable_wins_over_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env").write_text("OLLAMA_BASE_URL=http://localhost:11434\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)  # LLMSettings lit le .env du dossier courant
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://172.20.0.1:11434")

    assert LLMSettings().ollama_base_url == "http://172.20.0.1:11434"


def test_env_file_is_used_when_no_environment_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env").write_text("OLLAMA_BASE_URL=http://10.0.0.5:11434\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)

    assert LLMSettings().ollama_base_url == "http://10.0.0.5:11434"


def test_agent_llm_with_gemini_is_not_available_yet() -> None:
    with pytest.raises(NotImplementedError):
        build_agent_llm(LLMSettings(llm_provider="gemini"))


def test_agent_and_extraction_models_are_set_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLLAMA_MODEL", "modele-extraction")
    monkeypatch.setenv("OLLAMA_AGENT_MODEL", "modele-chef")

    settings = LLMSettings()

    assert (settings.ollama_model, settings.ollama_agent_model) == (
        "modele-extraction",
        "modele-chef",
    )


def test_gpu_layers_and_threads_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLLAMA_NUM_GPU", "16")
    monkeypatch.setenv("OLLAMA_NUM_THREAD", "4")

    settings = LLMSettings()

    assert (settings.ollama_num_gpu, settings.ollama_num_thread) == (16, 4)


def test_default_agent_model_is_the_one_of_adr_0005(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)  # sans .env, comme un clone neuf
    for name in ("OLLAMA_AGENT_MODEL", "OLLAMA_AGENT_THINK"):
        monkeypatch.delenv(name, raising=False)

    settings = LLMSettings()

    assert (settings.ollama_agent_model, settings.ollama_agent_think) == ("granite4.2:3b", False)
