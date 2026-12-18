"""Évaluation générique du routage d'un agent : bon outil, bonne réponse, latence, tokens."""

import math
import statistics
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from pydantic import BaseModel, Field

from ai_toolkit.eval.fields import normalize
from ai_toolkit.harness.loop import AgentResult


class RoutingCase(BaseModel):
    id: str
    prompt: str
    expected_tools: list[str] = Field(description="outils attendus, sans ordre ; [] = aucun")
    answer_any: list[str] = Field(
        default_factory=list, description="la réponse doit contenir l'un de ces textes"
    )


@dataclass(frozen=True)
class RunResult:
    case_id: str
    expected: tuple[str, ...]
    called: tuple[str, ...]
    answer_ok: bool
    seconds: float
    output_tokens: int
    error: str | None = None

    @property
    def tools_ok(self) -> bool:
        return set(self.called) == set(self.expected)

    @property
    def ok(self) -> bool:
        return self.error is None and self.tools_ok and self.answer_ok


def called_tools(result: AgentResult) -> tuple[str, ...]:
    return tuple(c.name for m in result.messages for c in m.tool_calls)


def score(case: RoutingCase, result: AgentResult, seconds: float) -> RunResult:
    answer = normalize(result.answer)
    answer_ok = not case.answer_any or any(normalize(a) in answer for a in case.answer_any)
    return RunResult(
        case.id,
        tuple(case.expected_tools),
        called_tools(result),
        answer_ok,
        seconds,
        result.output_tokens,
    )


def run_routing(
    cases: Iterable[RoutingCase],
    agent: Callable[[str], AgentResult],
    runs: int = 1,
    progress: Callable[[str], None] | None = None,
) -> list[RunResult]:
    """Lance l'agent `runs` fois par cas. Une erreur compte comme un échec, sans tout arrêter."""
    results = []
    for case in cases:
        for i in range(1, runs + 1):
            start = time.perf_counter()
            try:
                result = score(case, agent(case.prompt), time.perf_counter() - start)
            except Exception as exc:
                seconds = time.perf_counter() - start
                error = f"{type(exc).__name__}: {exc}"[:200]
                result = RunResult(
                    case.id, tuple(case.expected_tools), (), False, seconds, 0, error
                )
            results.append(result)
            if progress is not None:
                status = "OK" if result.ok else "KO"
                progress(f"{case.id} {i}/{runs} {status} {result.seconds:.0f} s")
    return results


def percentile(values: list[float], q: float) -> float:
    """Percentile « au plus proche rang » : p95 de 20 valeurs = la 19e plus petite."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)] if ordered else 0.0


def markdown_report(title: str, results: list[RunResult]) -> str:
    n = len(results) or 1

    def rate(count: int) -> str:
        return f"{count}/{len(results)} ({count / n:.0%})"

    seconds = [r.seconds for r in results]
    tokens = [float(r.output_tokens) for r in results if r.error is None]
    missing = sum(1 for r in results if set(r.expected) - set(r.called))
    extra = sum(1 for r in results if set(r.called) - set(r.expected))
    lines = [
        f"# {title}",
        "",
        "| Indicateur | Valeur |",
        "|---|---|",
        f"| **Réussite** (bon outil et bonne réponse) | **{rate(sum(r.ok for r in results))}** |",
        f"| Bon choix d'outils | {rate(sum(r.tools_ok for r in results))} |",
        f"| Bonne réponse | {rate(sum(r.answer_ok for r in results))} |",
        f"| Outil attendu non appelé | {missing} |",
        f"| Outil appelé sans raison | {extra} |",
        f"| Erreurs | {sum(r.error is not None for r in results)} |",
        f"| Latence médiane / p95 | {percentile(seconds, 0.5):.1f} s / "
        f"{percentile(seconds, 0.95):.1f} s |",
        f"| Tokens générés (médiane) | {statistics.median(tokens) if tokens else 0:.0f} |",
        "",
    ]
    failures = [r for r in results if not r.ok]
    if failures:
        lines += [
            "## Échecs",
            "",
            "| Cas | Outils attendus | Outils appelés | Réponse | Durée | Erreur |",
            "|---|---|---|---|---|---|",
        ]
        for r in failures:
            lines.append(
                f"| {r.case_id} | {', '.join(r.expected) or 'aucun'} | "
                f"{', '.join(r.called) or 'aucun'} | {'ok' if r.answer_ok else 'fausse'} | "
                f"{r.seconds:.0f} s | {r.error or ''} |"
            )
        lines.append("")
    return "\n".join(lines)
