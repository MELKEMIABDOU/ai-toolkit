from ai_toolkit.harness.grounding import numbers, ungrounded

SOURCES = [
    "Taux : 2,75\u00a0%, 2,90\u00a0% et 3,15\u00a0%.",
    "251.712",
    "Remise 5 %.",
    "Total 1 234,50 €",
]


def test_an_invented_number_is_reported() -> None:
    assert ungrounded("Le taux est de 0,75 %.", SOURCES) == ("0,75",)
    assert ungrounded("3,50 % puis 2,75 %", SOURCES) == ("3,50",)


def test_same_value_written_differently_or_rounded_is_grounded() -> None:
    assert ungrounded("Taux de 2,9 % et 3.15%", SOURCES) == ()  # 2,90 = 2,9 ; point ou virgule
    assert ungrounded("Total TTC : 251,71 €", SOURCES) == ()  # arrondi de 251,712
    assert ungrounded("Remise de 5 %, total 1 234,50 €", SOURCES) == ()


def test_whole_number_answer_is_not_matched_by_truncating_a_source() -> None:
    assert ungrounded("Le taux est de 2 %.", ["Taux : 2,75 %."]) == ("2",)


def test_years_and_plain_quantities_are_not_checked() -> None:
    assert ungrounded("En 2026, 12 cartons livrés le 17 décembre.", []) == ()


def test_thousands_separators_are_understood() -> None:
    assert [value for _, value in numbers("1,234.50 et 1.234,50")] == [1234.50, 1234.50]


def test_whole_amounts_are_checked() -> None:
    answer = "Vendu 742 € ici, $1,299 là-bas, 1 899 € neuf, 12 cartons."

    assert ungrounded(answer, []) == ("742", "1,299", "1 899")
    assert ungrounded(answer, ["| Katana | 742,00 | 1299 | 1.899 |"]) == ()  # sans unité


def test_thousands_written_with_a_space_match_the_calculator() -> None:
    assert ungrounded("Total : 1 234,50 €", ["1234.5"]) == ()
    assert ungrounded("Total : 9 234,50 €", ["1234.5"]) == ("9 234,50",)


def test_a_whole_percentage_needs_more_than_the_same_digit_in_a_source() -> None:
    assert ungrounded("Le taux est de 2 %.", ["Page 2 sur 7."]) == ("2",)


def test_without_tools_only_amounts_and_percentages_are_checked() -> None:
    answer = "Écran de 15,6 pouces, à 742 €, soit 20 % de moins."

    assert ungrounded(answer, [], used_tools=False) == ("742", "20")
