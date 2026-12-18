from pathlib import Path

import pytest

from ai_toolkit.harness.builtin import ReadFileArgs, calculate, make_read_file


@pytest.mark.parametrize(
    ("expression", "expected"),
    [("0.1 + 0.2", "0.3"), ("1234.5 * 17.5 / 100", "216.0375"), ("-(2 + 3) ** 2", "-25")],
)
def test_calculate_is_exact(expression: str, expected: str) -> None:
    assert format(calculate(expression).normalize(), "f") == expected


@pytest.mark.parametrize(
    "expression", ["__import__('os').system('ls')", "open('.env')", "x + 1", "9 ** 9 ** 9"]
)
def test_calculate_refuses_anything_but_arithmetic(expression: str) -> None:
    with pytest.raises(ValueError):
        calculate(expression)


def test_read_file_reads_inside_its_folder(tmp_path: Path) -> None:
    (tmp_path / "bc.txt").write_text("Commande BC-1", encoding="utf-8")
    read_file = make_read_file(tmp_path)

    assert read_file.func(ReadFileArgs(path="bc.txt")) == "Commande BC-1"


@pytest.mark.parametrize("path", ["../secret.txt", "/etc/passwd"])
def test_read_file_refuses_to_leave_its_folder(tmp_path: Path, path: str) -> None:
    root = tmp_path / "docs"
    root.mkdir()
    (tmp_path / "secret.txt").write_text("clé", encoding="utf-8")

    with pytest.raises(PermissionError):
        make_read_file(root).func(ReadFileArgs(path=path))
