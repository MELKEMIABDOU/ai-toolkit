from pathlib import Path

import pytest

from ai_toolkit.harness.builtin import ReadFileArgs, calculate, make_read_file


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("0.1 + 0.2", "0.3"),
        ("1234.5 * 17.5 / 100", "216.0375"),
        ("-(2 + 3) ** 2", "-25"),
        ("round(2.675, 2)", "2.68"),  # arrondi commercial (Python donnerait 2.67)
        ("round(209.755)", "210"),
        ("sqrt(16)", "4"),
        ("round(sqrt(2), 4)", "1.4142"),
        ("max(3, 7.5, -1) - min(4, 2)", "5.5"),
        ("abs(-12.4)", "12.4"),
        ("round(1000 * (1 + 0.03) ** 10, 2)", "1343.92"),  # intérêts composés
        ("round(pi * 2 ** 2, 4)", "12.5664"),
        ("log10(1000)", "3"),
        ("1234,50 * 17,5 / 100", "216.0375"),  # virgule décimale à la française
    ],
)
def test_calculate_is_exact(expression: str, expected: str) -> None:
    assert format(calculate(expression).normalize(), "f") == expected


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('ls')",
        "open('.env')",
        "x + 1",
        "9 ** 9 ** 9",
        "round(2.5, ndigits=1)",  # pas d'argument nommé
        "round(2.5, 1.5)",
        "math.sqrt(2)",  # pas d'attribut
        "sqrt.__class__",
    ],
)
def test_calculate_refuses_anything_but_arithmetic(expression: str) -> None:
    with pytest.raises(ValueError):
        calculate(expression)


def test_a_misplaced_comma_gets_a_helpful_error() -> None:
    with pytest.raises(ValueError, match="écris les décimales avec un point"):
        calculate("sqrt(16), 5")  # avec une fonction, la virgule n'est pas convertie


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
