from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from ai_toolkit.api.app import create_app
from ai_toolkit.core.llm.http import ProviderError
from ai_toolkit.core.ports.agent import AgentMessage, LLMReply, ToolCall, ToolSpec
from ai_toolkit.ui.app import HOST, api_history, ask, build_ui, has_file, mount_ui


class ScriptedLLM:
    def __init__(self, *replies: AgentMessage) -> None:
        self.replies = list(replies)
        self.seen: list[list[AgentMessage]] = []

    def reply(self, messages: Sequence[AgentMessage], tools: Sequence[ToolSpec]) -> LLMReply:
        self.seen.append(list(messages))
        if not self.replies:
            raise ProviderError("ConnectTimeout vers http://172.20.224.1:11434")
        return LLMReply(self.replies.pop(0), input_tokens=100, output_tokens=10)


def api_client(llm: ScriptedLLM) -> Any:
    return TestClient(create_app(llm))  # même usage que httpx.Client, mais un autre type


def test_the_answer_comes_with_the_tool_calls() -> None:
    call = ToolCall("c1", "calculator", {"expression": "6*7"})
    llm = ScriptedLLM(
        AgentMessage("assistant", tool_calls=(call,)), AgentMessage("assistant", "42")
    )

    tools, answer = ask(api_client(llm), {"text": "6 fois 7 ?", "files": []}, [])

    assert answer.content == "42"
    assert 'calculator({"expression": "6*7"})' in str(tools.content)


def test_an_attached_file_reaches_the_agent(tmp_path: Path) -> None:
    (tmp_path / "note.txt").write_text("Livraison mardi.", encoding="utf-8")
    call = ToolCall("c1", "read_file", {"path": "note.txt"})
    llm = ScriptedLLM(
        AgentMessage("assistant", tool_calls=(call,)), AgentMessage("assistant", "Mardi.")
    )
    message = {"text": "Quand ?", "files": [str(tmp_path / "note.txt")]}

    assert ask(api_client(llm), message, [])[-1].content == "Mardi."
    assert "Livraison mardi." in llm.seen[1][-1].content


def test_the_web_stays_off_after_an_attached_file() -> None:
    sent: list[dict[str, Any]] = []

    class Client:
        def post(self, url: str, json: dict[str, Any]) -> httpx.Response:
            sent.append(json)
            raise httpx.ConnectError("arrêt du test")

    client: Any = Client()
    with_file = [{"role": "user", "content": [{"type": "file", "file": {"path": "a.pdf"}}]}]

    ask(client, {"text": "Et la remise ?"}, with_file)
    ask(client, {"text": "Bonjour"}, [{"role": "user", "content": "Salut"}])

    assert [body["private"] for body in sent] == [True, False]
    assert has_file({"path": "a.pdf"}) and not has_file([{"type": "text", "text": "x"}])


def test_history_keeps_only_questions_and_answers() -> None:
    history = api_history(
        [
            {"role": "user", "content": [{"type": "text", "text": "Bonjour"}]},
            {"role": "user", "content": [{"type": "file", "file": {"path": "a.pdf"}}]},
            {"role": "user", "content": ["Et après ?"]},
            {"role": "assistant", "content": "calculator(…)", "metadata": {"title": "Outils"}},
            {"role": "assistant", "content": "x" * 5000, "metadata": None},
        ]
    )

    assert [turn["role"] for turn in history] == ["user", "user", "assistant"]
    assert [turn["content"] for turn in history[:2]] == ["Bonjour", "Et après ?"]
    assert len(history[2]["content"]) == 4000  # sinon l'API refuserait la suite


def test_a_model_failure_shows_no_internal_details() -> None:
    [error] = ask(api_client(ScriptedLLM()), {"text": "Bonjour"}, [])

    assert "n'a pas répondu" in str(error.content) and "172.20" not in str(error.content)


def test_the_ui_is_local_and_loads_nothing_from_outside() -> None:
    llm = ScriptedLLM()
    app = mount_ui(create_app(llm), api_client(llm), "modele-test")

    page = TestClient(app, base_url="http://localhost").get("/ui/")

    chatbot = next(
        c["props"]
        for c in build_ui(api_client(llm), "modele-test").config["components"]
        if c["type"] == "chatbot"
    )

    assert HOST == "127.0.0.1"
    assert "share" not in chatbot["buttons"]  # partager = publier chez Hugging Face
    assert page.status_code == 200
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert TestClient(app, base_url="http://pirate.example").get("/ui/").status_code == 400
