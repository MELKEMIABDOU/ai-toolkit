"""La boucle d'agent : le modèle choisit, le code exécute, jusqu'à la réponse ou un garde-fou."""

import time
import uuid
from dataclasses import dataclass
from importlib.resources import files
from typing import Literal

from ai_toolkit.core.ports.agent import AgentMessage, ToolCallingLLM
from ai_toolkit.harness.journal import JsonlJournal
from ai_toolkit.harness.tools import ToolRegistry

PROMPT_VERSION = "system.v1"
StopReason = Literal["final", "max_steps", "token_budget"]


def load_system_prompt(version: str = PROMPT_VERSION) -> str:
    return (files(__package__) / "prompts" / f"{version}.md").read_text(encoding="utf-8")


@dataclass(frozen=True)
class Limits:
    max_steps: int = 8
    tool_timeout_s: float = 30.0
    max_total_tokens: int = 20_000


@dataclass(frozen=True)
class AgentResult:
    answer: str
    stop_reason: StopReason
    steps: int
    input_tokens: int
    output_tokens: int
    messages: list[AgentMessage]


def run_agent(
    llm: ToolCallingLLM,
    registry: ToolRegistry,
    user_prompt: str,
    *,
    system: str | None = None,
    limits: Limits = Limits(),
    journal: JsonlJournal | None = None,
) -> AgentResult:
    run_id = uuid.uuid4().hex[:8]
    messages = [
        AgentMessage("system", system if system is not None else load_system_prompt()),
        AgentMessage("user", user_prompt),
    ]
    tokens_in = tokens_out = 0

    def result(answer: str, reason: StopReason, step: int) -> AgentResult:
        return AgentResult(answer, reason, step, tokens_in, tokens_out, messages)

    for step in range(1, limits.max_steps + 1):
        start = time.perf_counter()
        reply = llm.reply(messages, registry.specs())
        tokens_in += reply.input_tokens
        tokens_out += reply.output_tokens
        messages.append(reply.message)

        tool_log = []
        for call in reply.message.tool_calls:
            t0 = time.perf_counter()
            outcome = registry.run(call, limits.tool_timeout_s)
            messages.append(
                AgentMessage("tool", outcome.content, tool_call_id=call.id, name=call.name)
            )
            tool_log.append(
                {
                    "name": call.name,
                    "arguments": call.arguments,
                    "is_error": outcome.is_error,
                    "seconds": round(time.perf_counter() - t0, 3),
                    "output": outcome.content[:200],
                }
            )

        if journal is not None:
            journal.write(
                {
                    "run_id": run_id,
                    "step": step,
                    "seconds": round(time.perf_counter() - start, 3),
                    "input_tokens": reply.input_tokens,
                    "output_tokens": reply.output_tokens,
                    "text": reply.message.content[:500],
                    "tool_calls": tool_log,
                }
            )

        if not reply.message.tool_calls:
            return result(reply.message.content, "final", step)
        if tokens_in + tokens_out >= limits.max_total_tokens:
            return result("Arrêt : budget de tokens atteint.", "token_budget", step)

    return result("Arrêt : nombre maximal d'étapes atteint.", "max_steps", limits.max_steps)
