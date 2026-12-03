"""The shared search phrase parser."""

from decimal import Decimal

from gorbusha.core.search import matches_tokens, parse_search


def test_words_stop_words_and_a_price_ceiling() -> None:
    query = parse_search("айфон 15 до 20 000 рублей")

    assert query.tokens == ("iphone", "15")
    assert query.max_price == Decimal("20000")
    assert query.min_price is None


def test_a_request_finds_latin_brand_names() -> None:
    query = parse_search("хочу самый крутой и дорогой макбук")

    assert query.tokens == ("macbook",)
    assert matches_tokens("MacBook Air 13 M5", query.tokens)


def test_a_price_floor_and_no_words() -> None:
    query = parse_search("от 1000")

    assert query.tokens == ()
    assert query.empty is True
    assert query.min_price == Decimal("1000")


def test_tokens_match_case_and_yo() -> None:
    assert matches_tokens("Наушники Sony XM5", ("sony", "xm5"))
    assert matches_tokens("Плёнка защитная", ("пленка",))
    assert not matches_tokens("Наушники Sony", ("samsung",))
