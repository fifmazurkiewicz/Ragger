import pytest

from ragger.query_text import normalize_query


@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("przelew sto dwadzieścia pięć złotych", "przelew 125 zł"),
        ("cztery dziewięćdziesiąt dziewięć złotych", "4,99 zł"),
        ("dwa tysiące pięćset zł", "2500 zł"),
        ("jedenaście złotych", "11 zł"),
        ("trzy procent od transakcji", "3 % od transakcji"),
        ("wypłata 100 PLN", "wypłata 100 zł"),
        ("Ile kosztuje konto?", "Ile kosztuje konto?"),
    ],
)
def test_spoken_numbers_and_currency_become_digits(spoken, expected):
    assert normalize_query(spoken) == expected


def test_adjacent_unrelated_numbers_are_not_merged():
    assert normalize_query("pięć dwa") == "5 2"
