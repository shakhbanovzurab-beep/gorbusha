"""The shared search phrase parser."""

from decimal import Decimal

from gorbusha.core.search import matches_search, matches_tokens, parse_search, search_score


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


def test_russian_spelling_finds_the_latin_product_name() -> None:
    assert matches_search("айпад", ["iPad"])
    assert matches_search("айпад", ["Apple iPad Pro 11"])
    assert matches_search("айпад", ["iPad Air 11"])
    assert not matches_search("айпад", ["Samsung Galaxy"])
    assert not matches_search("айпад", ["Планшет Samsung"])


def test_latin_spelling_finds_the_russian_product_name() -> None:
    assert matches_search("iPad", ["Айпад Про"])
    assert matches_search("ipad", ["iPad"])
    assert matches_search("самсунгами", ["Samsung Galaxy S26"])
    assert matches_search("samsng", ["Samsung Galaxy S26"])


def test_word_occurrence_and_partial_match() -> None:
    assert matches_search("iPad", ["iPad Pro"])
    assert matches_search("Pad", ["iPad"])
    assert matches_search("про ipad", ["Apple iPad Pro"])
    assert matches_search("айпад про", ["Apple iPad Pro"])
    assert not matches_search("iPad", ["Samsung Galaxy"])


def test_relevance_ranks_exact_then_prefix_then_inside() -> None:
    exact = search_score("айпад", ["iPad"])
    prefix = search_score("айпад", ["iPad Pro"])
    inside = search_score("айпад", ["Чехол для iPad"])
    assert exact > prefix > inside > 0


def test_parse_search_reads_names_and_skips_request_words() -> None:
    query = parse_search("найди айпад про")
    assert query.tokens == ("ipad", "pro")


def test_rare_catalog_names_match_russian_pronunciation() -> None:
    whoop = ["Whoop MG SuperKnit Luxe Obsidian Life", "Whoop", "wearables"]
    assert matches_search("вуп", whoop)
    assert matches_search("вуп люкс", whoop)
    assert matches_search("супернит", whoop)
    assert matches_search("синкбук", ["Thinkbook 16G8IAL", "Lenovo", "laptops"])
    assert matches_search("вейфарер", ["Wayfarer (Gen 3) G15 Green Havana", "Meta", "glasses"])
    assert matches_search("очки", ["Wayfarer (Gen 3) G15 Green Havana", "Meta", "glasses"])
    assert matches_search("планшет", ["Xiaomi Pad 8 Pro", "Xiaomi", "tablets"])
    assert matches_search("наушники", ["Galaxy Buds 4 Pro", "Samsung", "audio"])
