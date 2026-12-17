from pydantic import BaseModel

from ai_toolkit.eval.fields import flatten, normalize
from ai_toolkit.skills.adv.evaluate import evaluate, load_cases


def test_ten_cases_with_unique_ids() -> None:
    ids = [case_id for case_id, _, _ in load_cases()]
    assert len(ids) == 10
    assert len(set(ids)) == len(ids)


def test_every_expected_value_is_written_in_its_document() -> None:
    """Garde-fou contre les fautes d'annotation : on n'attend que ce qui est écrit."""
    for case_id, document, expected in load_cases():
        for path, value in flatten(expected.model_dump(mode="json")).items():
            if isinstance(value, str):
                assert normalize(value) in normalize(document), f"{case_id} {path}={value!r}"


class PerfectLLM:
    """Répond toujours la bonne réponse : l'évaluation doit donner 100 %."""

    def __init__(self) -> None:
        self.answers = {document: expected for _, document, expected in load_cases()}

    def generate_json[T: BaseModel](self, system: str, prompt: str, schema: type[T]) -> T:
        return schema.model_validate(self.answers[prompt].model_dump())


def test_perfect_llm_scores_100_percent() -> None:
    results = evaluate(PerfectLLM())
    assert all(all(r.fields.values()) for r in results)
