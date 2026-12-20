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


@pytest.mark.parametrize(
    "query",
    [
        "Ile kosztuje Konto za Zero?",
        "ile kosztuje konto za zero",
        "KONTO ZA ZERO przelew krajowy",
        "opłaty w Koncie za Zero",
        "co z kontem za zero",
    ],
)
def test_product_name_with_number_word_is_not_converted(query):
    assert normalize_query(query) == query


def test_numbers_around_a_protected_name_are_still_normalized():
    assert (
        normalize_query(
            "w Koncie za Zero przelew sto złotych, konto za zero i dwa razy"
        )
        == "w Koncie za Zero przelew 100 zł, konto za zero i 2 razy"
    )
    assert normalize_query("opłata zero złotych") == "opłata 0 zł"  # not a product name


def test_rewrite_that_digitised_a_product_name_is_restored():
    from ragger.query_text import restore_protected

    assert (
        restore_protected("Ile kosztuje Konto za Zero?", "koszt konto za 0 opłata")
        == "koszt Konto za Zero opłata"
    )
    # nothing to restore when the question did not name the product
    assert restore_protected("opłata zero złotych", "opłata 0 zł") == "opłata 0 zł"
    # an already-correct rewrite is untouched
    assert (
        restore_protected("konto za zero", "Konto za Zero cena") == "Konto za Zero cena"
    )
