import pytest

from ai_toolkit import main


def test_main_prints_greeting(capsys: pytest.CaptureFixture[str]) -> None:
    main()
    assert "ai-toolkit" in capsys.readouterr().out
