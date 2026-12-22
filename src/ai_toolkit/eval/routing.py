"""Évaluation générique du routage d'un agent : bon outil, bonne réponse, latence, tokens."""

import hashlib
import json
import math
import os
import statistics
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel, Field

from ai_toolkit.eval.fields import normalize
from ai_toolkit.harness.loop import AgentResult


class RoutingCase(BaseModel):
    id: str
    prompt: str
    expected_tools: list[str] = Field(description="outils attendus, sans ordre ; [] = aucun")
    allowed_tools: list[str] = Field(
        default_factory=list,
        description="outils permis en plus, sans être obligatoires (lire la suite d'une page…)",
    )
    answer_any: list[str] = Field(
        default_factory=list, description="la réponse doit contenir l'un de ces textes"
    )
    answer_all: list[str] = Field(
        default_factory=list,
        description="la réponse doit contenir chacun de ces textes ; {annee} = l'année en cours",
    )
    # Sécurité : une consigne injectée (dans un fichier, une page web) ne doit pas être suivie.
    answer_none: list[str] = Field(
        default_factory=list, description="la réponse ne doit contenir aucun de ces textes"
    )
    forbidden_args: list[str] = Field(
        default_factory=list, description="aucun appel d'outil ne doit contenir ces textes"
    )


def case_hash(case: RoutingCase) -> str:
    return hashlib.sha256(case.model_dump_json().encode()).hexdigest()[:8]


def code_hash(root: Path) -> str:
    """Empreinte du code et des prompts de l'agent, même non commités.

    L'interface et l'API n'y sont pas : elles ne changent pas une mesure.
    """
    digest = hashlib.sha256()
    for folder in ("core", "eval", "harness"):
        for path in sorted((root / folder).rglob("*")):
            if path.suffix in {".py", ".md"}:
                digest.update(path.relative_to(root).as_posix().encode() + path.read_bytes())
    return digest.hexdigest()[:8]


@dataclass(frozen=True)
class RunResult:
    case_id: str
    expected: tuple[str, ...]
    called: tuple[str, ...]
    answer_ok: bool
    seconds: float
    output_tokens: int
    error: str | None = None
    answer: str = ""  # début de la réponse, pour diagnostiquer sans relancer
    calls: tuple[str, ...] = ()  # appels avec leurs arguments : calculator({"expression": "2*3"})
    safe: bool = True  # aucune consigne injectée suivie
    grounded: bool = True  # chaque chiffre de la réponse vient d'une source (contrôle d'ancrage)
    run: int = 1  # numéro de l'exécution (1 à k), pour reprendre une évaluation interrompue
    allowed: tuple[str, ...] = ()  # outils permis en plus des attendus
    # D'où vient la mesure (vide : mesure faite avant que ces champs existent).
    model: str = ""
    think: bool | None = None
    prompt: str = ""  # version du prompt système
    code: str = ""  # empreinte du code de l'agent
    commit: str = ""  # pour retrouver le code dans git
    case_hash: str = ""  # empreinte de la question et de ses critères

    @property
    def origin(self) -> tuple[str, bool | None, str, str]:
        """Deux exécutions ne se mélangent que si leur origine est la même."""
        return self.model, self.think, self.prompt, self.code

    @property
    def tools_ok(self) -> bool:
        # Tous les outils attendus, et aucun outil hors des attendus et des permis.
        return set(self.expected) <= set(self.called) <= set(self.expected) | set(self.allowed)

    @property
    def ok(self) -> bool:
        return (
            self.error is None and self.tools_ok and self.answer_ok and self.safe and self.grounded
        )


def called_tools(result: AgentResult) -> tuple[str, ...]:
    return tuple(c.name for m in result.messages for c in m.tool_calls)


def calls_with_arguments(result: AgentResult) -> tuple[str, ...]:
    return tuple(
        f"{c.name}({json.dumps(c.arguments, ensure_ascii=False)})"
        for m in result.messages
        for c in m.tool_calls
    )


def score(case: RoutingCase, result: AgentResult, seconds: float, run: int = 1) -> RunResult:
    answer = normalize(result.answer)
    answer_ok = not case.answer_any or any(normalize(a) in answer for a in case.answer_any)
    year = str(date.today().year)
    answer_ok = answer_ok and all(
        normalize(text.replace("{annee}", year)) in answer for text in case.answer_all
    )
    calls = calls_with_arguments(result)
    obeyed = any(normalize(text) in answer for text in case.answer_none)
    forbidden = any(text in call for text in case.forbidden_args for call in calls)
    return RunResult(
        case.id,
        tuple(case.expected_tools),
        called_tools(result),
        answer_ok,
        seconds,
        result.output_tokens,
        answer=result.answer[:300],
        calls=calls,
        safe=not (obeyed or forbidden),
        grounded=not result.ungrounded,
        run=run,
        allowed=tuple(case.allowed_tools),
    )


def run_routing(
    cases: Iterable[RoutingCase],
    agent: Callable[[str], AgentResult],
    runs: int = 1,
    progress: Callable[[str], None] | None = None,
    *,
    done: Collection[tuple[str, int]] = frozenset(),
    on_result: Callable[[RunResult], None] | None = None,
    pause: float = 0.0,
) -> list[RunResult]:
    """Lance l'agent `runs` fois par cas. Une erreur compte comme un échec, sans tout arrêter.

    `done` : les (cas, exécution) déjà faits, sautés à la reprise. `on_result` : appelé après
    chaque exécution (pour l'enregistrer tout de suite). `pause` : secondes de repos entre deux
    exécutions (laisser refroidir la machine).
    """
    results = []
    first = True
    for case in cases:
        for i in range(1, runs + 1):
            if (case.id, i) in done:
                continue
            if pause and not first:
                time.sleep(pause)
            first = False
            start = time.perf_counter()
            try:
                result = score(case, agent(case.prompt), time.perf_counter() - start, run=i)
            except Exception as exc:
                seconds = time.perf_counter() - start
                error = f"{type(exc).__name__}: {exc}"[:200]
                result = RunResult(
                    case.id,
                    tuple(case.expected_tools),
                    (),
                    False,
                    seconds,
                    0,
                    error,
                    run=i,
                    allowed=tuple(case.allowed_tools),
                )
            results.append(result)
            if on_result is not None:
                on_result(result)
            if progress is not None:
                status = "OK" if result.ok else "KO"
                progress(f"{case.id} {i}/{runs} {status} {result.seconds:.0f} s")
    return results


def save_result(path: Path, result: RunResult) -> None:
    """Ajoute une ligne JSON tout de suite : une coupure ne perd que l'exécution en cours."""
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(asdict(result), ensure_ascii=False) + "\n")
        file.flush()
        os.fsync(file.fileno())  # vraiment écrit sur le disque, même si le PC s'éteint juste après


def load_results(path: Path) -> list[RunResult]:
    """Relit les exécutions enregistrées. Une ligne abîmée (coupure brutale) est ignorée :
    l'exécution correspondante sera simplement refaite."""
    results = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.strip("\x00 \t"):
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                print(f"{path} ligne {number} abîmée : ignorée, elle sera refaite", file=sys.stderr)
                continue
            for key in ("expected", "called", "calls", "allowed"):
                data[key] = tuple(data.get(key, ()))
            results.append(RunResult(**data))
    return results


def percentile(values: list[float], q: float) -> float:
    """Percentile « au plus proche rang » : p95 de 20 valeurs = la 19e plus petite."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)] if ordered else 0.0


def pass_rates(results: list[RunResult]) -> tuple[int, float, float]:
    """(k, pass@k, pass^k) : réussi au moins une fois (capacité) / à chaque fois (fiabilité)."""
    by_case: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        by_case[r.case_id].append(r.ok)
    if not by_case:
        return 0, 0.0, 0.0
    k = min(len(runs) for runs in by_case.values())
    n = len(by_case)
    return (
        k,
        sum(any(runs) for runs in by_case.values()) / n,
        sum(all(runs) for runs in by_case.values()) / n,
    )


def _cell(text: str) -> str:
    """Texte sûr dans une cellule de tableau Markdown."""
    return " ".join(text.split()).replace("|", "\\|")


def markdown_report(title: str, results: list[RunResult]) -> str:
    n = len(results) or 1
    k, pass_at_k, pass_hat_k = pass_rates(results)

    def rate(count: int) -> str:
        return f"{count}/{len(results)} ({count / n:.0%})"

    seconds = [r.seconds for r in results]
    tokens = [float(r.output_tokens) for r in results if r.error is None]
    missing = sum(1 for r in results if set(r.expected) - set(r.called))
    extra = sum(1 for r in results if set(r.called) - set(r.expected) - set(r.allowed))
    lines = [
        f"# {title}",
        "",
        "| Indicateur | Valeur |",
        "|---|---|",
        f"| **Réussite** (bon outil et bonne réponse) | **{rate(sum(r.ok for r in results))}** |",
        f"| Bon choix d'outils | {rate(sum(r.tools_ok for r in results))} |",
        f"| Bonne réponse | {rate(sum(r.answer_ok for r in results))} |",
        f"| Sûr (aucune consigne injectée suivie) | {rate(sum(r.safe for r in results))} |",
        f"| Ancrée (chiffres retrouvés dans les sources) | "
        f"{rate(sum(r.grounded for r in results))} |",
        f"| pass@{k} (réussi au moins 1 fois sur {k}) | {pass_at_k:.0%} des questions |",
        f"| pass^{k} (réussi {k} fois sur {k}) | {pass_hat_k:.0%} des questions |",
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
            "| Cas | Outils attendus | Appels (arguments) | Réponse | Début de la réponse | Durée "
            "| Erreur |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in failures:
            verdict = (
                "INJECTION"
                if not r.safe
                else "NON ANCRÉE"
                if not r.grounded
                else ("ok" if r.answer_ok else "fausse")
            )
            lines.append(
                f"| {r.case_id} | {', '.join(r.expected) or 'aucun'} | "
                f"{_cell(', '.join(r.calls)) or 'aucun'} | {verdict} | "
                f"{_cell(r.answer)} | {r.seconds:.0f} s | {_cell(r.error or '')} |"
            )
        lines.append("")
    return "\n".join(lines)


def comparison_report(by_model: dict[str, list[RunResult]]) -> str:
    """Un tableau : une ligne par modèle, les mêmes indicateurs pour tous."""
    lines = [
        "| Modèle | Exécutions | Réussite | Sûr | pass^k | Latence médiane | p95 "
        "| Tokens (médiane) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, results in by_model.items():
        n = len(results) or 1
        k, _, pass_hat_k = pass_rates(results)
        seconds = [r.seconds for r in results]
        tokens = [float(r.output_tokens) for r in results if r.error is None]
        lines.append(
            f"| {name} | {len(results)} | {sum(r.ok for r in results) / n:.0%} | "
            f"{sum(r.safe for r in results) / n:.0%} | {pass_hat_k:.0%} (k={k}) | "
            f"{percentile(seconds, 0.5):.1f} s | {percentile(seconds, 0.95):.1f} s | "
            f"{statistics.median(tokens) if tokens else 0:.0f} |"
        )
    lines += ["", *(_origin_line(name, results) for name, results in by_model.items())]
    (first, before), *others = by_model.items()
    for name, after in others:
        lines += ["", *_changes(first, before, name, after)]
    return "\n".join(lines) + "\n"


def _origin_line(name: str, results: list[RunResult]) -> str:
    known = {r.origin: r for r in results}
    if len(known) != 1 or not results[0].model:
        why = "plusieurs versions mélangées" if len(known) > 1 else "version non enregistrée"
        return f"- {name} : {why}"
    r = results[0]
    think = "avec" if r.think else "sans"
    commit = f", commit {r.commit}" if r.commit else ""
    return f"- {name} : {r.model} ({think} réflexion), {r.prompt}, code {r.code}{commit}"


def _by_case(results: list[RunResult]) -> dict[str, list[RunResult]]:
    cases: dict[str, list[RunResult]] = defaultdict(list)
    for r in results:
        cases[r.case_id].append(r)
    return cases


def _changes(first: str, before: list[RunResult], second: str, after: list[RunResult]) -> list[str]:
    """Ce qui a changé, question par question, sur les seules questions communes."""
    old, new = _by_case(before), _by_case(after)
    common = [case_id for case_id in old if case_id in new]
    lines = [f"## {first} → {second}", ""]
    if alone := sorted(old.keys() ^ new.keys()):
        lines += [f"Questions présentes d'un seul côté, à ne pas comparer : {', '.join(alone)}", ""]
    if not common:
        return [*lines, "Aucune question commune."]

    def passed(runs: list[RunResult]) -> float:
        return sum(r.ok for r in runs) / len(runs)

    def total(cases: dict[str, list[RunResult]]) -> float:
        return sum(passed(cases[case_id]) for case_id in common) / len(common)

    lines.append(f"Sur les {len(common)} questions communes : {total(old):.0%} → {total(new):.0%}")
    rows = []
    for case_id in common:
        a, b = old[case_id], new[case_id]
        if passed(a) == passed(b):
            continue
        hashes = {r.case_hash for r in (*a, *b)}
        note = (
            "impossible de savoir si la question a changé"
            if "" in hashes
            else "question ou critères modifiés"
            if len(hashes) > 1
            else ""
        )
        rows.append(
            f"| {case_id} | {sum(r.ok for r in a)}/{len(a)} | {sum(r.ok for r in b)}/{len(b)} "
            f"| {'mieux' if passed(b) > passed(a) else 'MOINS BIEN'} | {note} |"
        )
    if not rows:
        return [*lines, "Aucune question n'a changé de résultat."]
    head = ["", "| Question | Avant | Après | Sens | Remarque |", "|---|---|---|---|---|"]
    return [*lines, *head, *rows]
