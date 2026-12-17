from pathlib import Path

from pydantic import BaseModel

from ai_toolkit.eval.fields import (
    accuracy_by_field,
    compare,
    flatten,
    markdown_report,
    run_cases,
)


class Line(BaseModel):
    ref: str
    qty: str


class Doc(BaseModel):
    name: str
    note: str | None = None
    lines: list[Line]


EXPECTED = Doc(name="Acme", lines=[Line(ref="A", qty="1 200"), Line(ref="B", qty="3")])


def test_flatten_gives_paths_and_list_lengths() -> None:
    assert flatten({"a": [{"b": 1}], "c": None}) == {"a.length": 1, "a[0].b": 1, "c": None}


def test_compare_ignores_spaces_and_case() -> None:
    actual = Doc(name="ACME", lines=[Line(ref="A", qty="1200"), Line(ref="B", qty="4")])

    fields = compare(EXPECTED, actual)

    assert fields["name"] and fields["lines[0].qty"] and fields["note"]
    assert not fields["lines[1].qty"]


def test_missing_answer_is_all_wrong() -> None:
    assert not any(compare(EXPECTED, None).values())


def test_run_cases_keeps_going_after_an_error() -> None:
    def task(document: str) -> Doc:
        if document == "boom":
            raise RuntimeError("panne")
        return EXPECTED

    results = run_cases([("ok", "texte", EXPECTED), ("ko", "boom", EXPECTED)], task)

    assert all(results[0].fields.values())
    assert results[1].error == "RuntimeError: panne"
    assert accuracy_by_field(results)["lines[].qty"] == 0.5


def test_markdown_report_lists_failures() -> None:
    results = run_cases(
        [("ko", "x", EXPECTED)], lambda _: EXPECTED.model_copy(update={"name": "X"})
    )

    report = markdown_report("Test", results)

    assert "| `name` | 0% | ❌ |" in report
    assert "- **ko** : `name`" in report


def test_eval_never_imports_skills() -> None:
    """ADR 0002 : `eval` reste générique."""
    for path in Path("src/ai_toolkit/eval").rglob("*.py"):
        assert "ai_toolkit.skills" not in path.read_text(encoding="utf-8"), path
