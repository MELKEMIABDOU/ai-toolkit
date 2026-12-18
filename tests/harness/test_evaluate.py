from ai_toolkit.harness.chat import build_registry
from ai_toolkit.harness.evaluate import DATA, load_cases


def test_routing_cases_are_valid() -> None:
    cases = load_cases()
    tools = {spec.name for spec in build_registry(DATA / "docs").specs()}

    assert len({c.id for c in cases}) == len(cases)
    assert all(set(c.expected_tools) <= tools for c in cases)
    assert any(not c.expected_tools for c in cases)  # des questions sans outil
    assert (DATA / "docs" / "bc7.txt").is_file()
