from collections.abc import Sequence
from pathlib import Path

import pytest

from ai_toolkit.core.llm.http import ProviderError
from ai_toolkit.core.ports.agent import AgentMessage, LLMReply, ToolCall, ToolSpec
from ai_toolkit.harness.chat import build_registry, main


class ScriptedLLM:
    def __init__(self, *replies: AgentMessage) -> None:
        self.replies = list(replies)
        self.seen: list[list[AgentMessage]] = []

    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply:
        self.seen.append(list(messages))
        return LLMReply(self.replies.pop(0), input_tokens=100, output_tokens=10)


def test_read_file_exists_only_when_a_folder_is_given(tmp_path: Path) -> None:
    assert [s.name for s in build_registry(None).specs()] == ["calculator"]
    assert [s.name for s in build_registry(tmp_path).specs()] == [
        "calculator",
        "read_file",
        "read_document",
    ]


def test_single_prompt_shows_tool_calls_and_answer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    llm = ScriptedLLM(
        AgentMessage(
            "assistant", tool_calls=(ToolCall("c1", "calculator", {"expression": "6*7"}),)
        ),
        AgentMessage("assistant", "42"),
    )

    main(["--prompt", "6 fois 7 ?", "--journal", str(tmp_path / "j.jsonl")], llm=llm)

    out = capsys.readouterr().out
    assert '-> calculator({"expression": "6*7"})' in out
    assert "<- 42" in out
    assert "agent> 42" in out
    assert (tmp_path / "j.jsonl").exists()


def test_conversation_keeps_history_and_reset_forgets_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter(["Je m'appelle Ada.", "Comment je m'appelle ?", "/reset", "Et maintenant ?", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    llm = ScriptedLLM(*(AgentMessage("assistant", f"réponse {i}") for i in range(3)))

    main(["--journal", str(tmp_path / "j.jsonl")], llm=llm)

    roles_second_turn = [m.role for m in llm.seen[1]]
    assert roles_second_turn == ["system", "user", "assistant", "user"]
    assert [m.role for m in llm.seen[2]] == ["system", "user"]  # après /reset


class BrokenLLM:
    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply:
        raise ProviderError("Réponse vide de m")


def test_model_error_is_printed_not_raised(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["--prompt", "?", "--journal", str(tmp_path / "j.jsonl")], llm=BrokenLLM())

    assert "Erreur du modèle : Réponse vide de m" in capsys.readouterr().out
