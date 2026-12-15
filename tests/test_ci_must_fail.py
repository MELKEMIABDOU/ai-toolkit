def test_ci_must_fail() -> None:
    assert 1 + 1 == 3  # échec volontaire : vérifie que la CI bloque la fusion
