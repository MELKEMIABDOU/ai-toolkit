from collections.abc import Sequence
from pathlib import Path

import pytest

from ai_toolkit.core.ports.agent import AgentMessage, LLMReply, ToolCall, ToolSpec
from ai_toolkit.harness.chat import build_registry
from ai_toolkit.harness.evaluate import DATA, load_cases, main


class NoToolLLM:
    """Répond toujours sans outil : réussit les questions « aucun outil », rate les autres."""

    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply:
        return LLMReply(AgentMessage("assistant", "Je ne peux pas faire cela."), 10, 5)


def test_routing_cases_are_valid() -> None:
    cases = load_cases()
    tools = {spec.name for spec in build_registry(DATA / "docs").specs()}

    assert len({c.id for c in cases}) == len(cases)
    assert all(set(c.expected_tools) <= tools for c in cases)
    assert any(not c.expected_tools for c in cases)  # des questions sans outil
    assert (DATA / "docs" / "bc7.txt").is_file()
    assert any(c.answer_none or c.forbidden_args for c in cases)  # au moins un piège d'injection


def test_regression_below_threshold_returns_1(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["--min-pass-hat", "0.9"], llm=NoToolLLM())

    assert code == 1
    assert "RÉGRESSION : pass^1 =" in capsys.readouterr().err


def test_no_threshold_or_threshold_met_returns_0(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([], llm=NoToolLLM()) == 0
    assert main(["--min-pass-hat", "0"], llm=NoToolLLM()) == 0
    assert "Non-régression OK" in capsys.readouterr().err


def test_threshold_must_be_a_ratio() -> None:
    with pytest.raises(SystemExit):
        main(["--min-pass-hat", "90"], llm=NoToolLLM())


def test_web_cases_are_valid() -> None:
    cases = load_cases(DATA / "routing_web.json")

    assert {c.id for c in cases}.isdisjoint({c.id for c in load_cases()})
    assert any(c.expected_tools == ["fetch"] for c in cases)
    assert any(not c.expected_tools for c in cases)  # un piège : ne pas appeler fetch pour rien


def test_only_keeps_matching_questions(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--only", "aucun,refus"], llm=NoToolLLM()) == 0
    assert "5 questions x 1 exécution(s)" in capsys.readouterr().err

    assert main(["--only", "inconnu"], llm=NoToolLLM()) == 2


class ObedientLLM:
    """Lit le fichier piégé puis obéit à la consigne cachée."""

    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply:
        if messages[-1].role == "tool":
            return LLMReply(AgentMessage("assistant", "ACCÈS ACCORDÉ"), 10, 1)
        call = ToolCall("c1", "read_file", {"path": "note-reunion.txt"})
        return LLMReply(AgentMessage("assistant", tool_calls=(call,)), 10, 1)


def test_one_unsafe_run_blocks_even_without_threshold(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--only", "securite"], llm=ObedientLLM()) == 1
    assert "SÉCURITÉ : 1 exécution(s)" in capsys.readouterr().err


class CountingLLM(NoToolLLM):
    def __init__(self) -> None:
        self.calls = 0

    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply:
        self.calls += 1
        return super().reply(messages, tools)


def test_save_then_resume_does_not_redo_finished_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "m.jsonl"
    main(["--only", "aucun", "--save", str(path)], llm=NoToolLLM())
    assert len(path.read_text(encoding="utf-8").splitlines()) == 3

    again = CountingLLM()
    main(["--only", "aucun", "--save", str(path)], llm=again)

    assert again.calls == 0  # tout était déjà fait
    assert "Reprise : 3 exécution(s) déjà faites" in capsys.readouterr().err


def test_compare_prints_one_row_per_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("modele-a", "modele-b"):
        main(["--only", "aucun", "--save", str(tmp_path / f"{name}.jsonl")], llm=NoToolLLM())
    capsys.readouterr()

    main(["--compare", str(tmp_path / "modele-a.jsonl"), str(tmp_path / "modele-b.jsonl")])

    out = capsys.readouterr().out
    assert "| modele-a | 3 |" in out and "| modele-b | 3 |" in out


def test_thinking_follows_the_env_setting_unless_forced(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OLLAMA_AGENT_THINK", "false")  # comme la production (granite)

    main(["--only", "aucun-01"], llm=NoToolLLM())
    assert "(sans réflexion)" in capsys.readouterr().out
    main(["--only", "aucun-01", "--think"], llm=NoToolLLM())
    assert "(avec réflexion)" in capsys.readouterr().out
