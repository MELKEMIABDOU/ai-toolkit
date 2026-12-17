"""Évaluation générique d'une extraction : exactitude champ par champ."""

import re
import statistics
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

_SPACES = re.compile(r"\s+")
_INDEX = re.compile(r"\[\d+\]")


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    fields: dict[str, bool]  # chemin du champ → valeur juste ?
    seconds: float
    error: str | None = None


def normalize(value: object) -> str:
    """Comparaison tolérante : sans espaces ni majuscules (« 1 200 » == « 1200 »)."""
    return "" if value is None else _SPACES.sub("", str(value)).casefold()


def flatten(data: Any, prefix: str = "") -> dict[str, Any]:
    """`{"lines": [{"qty": "2"}]}` → `{"lines.length": 1, "lines[0].qty": "2"}`."""
    if isinstance(data, dict):
        flat: dict[str, Any] = {}
        for key, value in data.items():
            flat |= flatten(value, f"{prefix}.{key}" if prefix else key)
        return flat
    if isinstance(data, list):
        flat = {f"{prefix}.length": len(data)}
        for i, value in enumerate(data):
            flat |= flatten(value, f"{prefix}[{i}]")
        return flat
    return {prefix: data}


def compare(expected: BaseModel, actual: BaseModel | None) -> dict[str, bool]:
    """Chaque champ attendu est-il présent et égal dans la réponse ?"""
    exp = flatten(expected.model_dump(mode="json"))
    act = flatten(actual.model_dump(mode="json")) if actual is not None else {}
    return {
        path: path in act and normalize(act[path]) == normalize(value)
        for path, value in exp.items()
    }


def run_cases[T: BaseModel](
    cases: Iterable[tuple[str, str, T]], task: Callable[[str], T]
) -> list[CaseResult]:
    """Lance `task` sur chaque document. Une erreur compte comme « tout faux » sans arrêter."""
    results = []
    for case_id, document, expected in cases:
        start = time.perf_counter()
        actual: T | None
        try:
            actual, error = task(document), None
        except Exception as exc:
            actual, error = None, f"{type(exc).__name__}: {exc}"
        seconds = time.perf_counter() - start
        results.append(CaseResult(case_id, compare(expected, actual), seconds, error))
    return results


def accuracy_by_field(results: list[CaseResult]) -> dict[str, float]:
    """Exactitude par champ, toutes les lignes confondues (`lines[0].qty` → `lines[].qty`)."""
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for result in results:
        for path, ok in result.fields.items():
            total = totals[_INDEX.sub("[]", path)]
            total[0] += ok
            total[1] += 1
    return {path: ok / n for path, (ok, n) in sorted(totals.items())}


def markdown_report(title: str, results: list[CaseResult], threshold: float = 0.95) -> str:
    """Rapport lisible : exactitude par champ, cas en échec, latence."""
    by_field = accuracy_by_field(results)
    n_fields = sum(len(r.fields) for r in results)
    n_ok = sum(sum(r.fields.values()) for r in results)
    perfect = sum(all(r.fields.values()) for r in results)
    times = [r.seconds for r in results]
    answered = [r for r in results if r.error is None]
    answered_fields = sum(len(r.fields) for r in answered)
    answered_ok = sum(sum(r.fields.values()) for r in answered)
    on_answers = f"{answered_ok / answered_fields:.1%}" if answered_fields else "—"
    out = [
        f"# {title}",
        "",
        f"- Cas : {len(results)} ; entièrement justes : {perfect}",
        f"- Exactitude globale : {n_ok / n_fields:.1%}" if n_fields else "- Aucun champ",
        f"- Réponses : {len(answered)}/{len(results)} ; exactitude sur les réponses : {on_answers}",
        f"- Latence : médiane {statistics.median(times):.1f} s, max {max(times):.1f} s",
        "",
        f"| Champ | Exactitude | ≥ {threshold:.0%} |",
        "|---|---|---|",
    ]
    out += [
        f"| `{path}` | {acc:.0%} | {'✅' if acc >= threshold else '❌'} |"
        for path, acc in by_field.items()
    ]
    failures = [r for r in results if r.error or not all(r.fields.values())]
    if failures:
        out += ["", "## Cas en échec", ""]
        for r in failures:
            wrong = ", ".join(f"`{p}`" for p, ok in r.fields.items() if not ok)
            out.append(f"- **{r.case_id}** : {r.error or wrong}")
    return "\n".join(out) + "\n"
