"""Structured price intents, bounds and relevance ranking of showcase search."""

from decimal import Decimal

from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.search_plan import parse_search_plan
from gorbusha.features.shop_bot.application.search_rank import search_products

PRODUCTS = (
    ShopProduct("p1", "Phone", "A-1", "", "phones", Decimal("1000"), 5, "RUB"),
    ShopProduct(
        "p2", "Apple iPhone 15 128Gb Black", "A-2", "Apple", "phones", Decimal("80000"), 5, "RUB"
    ),
    ShopProduct(
        "p3",
        "Apple iPhone 15 Pro Max 256Gb",
        "A-3",
        "Apple",
        "phones",
        Decimal("120000"),
        5,
        "RUB",
    ),
    ShopProduct("p4", "Samsung Galaxy S26", "A-4", "Samsung", "phones", Decimal("90000"), 5, "RUB"),
    ShopProduct("p5", "Case", "A-5", "", "accessories", Decimal("500"), 5, "RUB"),
    ShopProduct("p6", "MacBook Air 13", "A-6", "Apple", "laptops", Decimal("150000"), 5, "RUB"),
)


def _names(query: str, *, limit: int = 8) -> list[str]:
    plan = parse_search_plan(query)
    return [product.name for product in search_products(PRODUCTS, plan, limit=limit)]


def test_superlatives_ignore_small_talk_and_detect_the_price_direction() -> None:
    most_expensive = parse_search_plan("Найди самый дорогой товар в каталоге!")
    cheapest = parse_search_plan("покажи самый дешёвый товар")
    plural = parse_search_plan("самые дорогие товары")
    in_stock = parse_search_plan("самый дорогой товар в наличии")

    assert most_expensive.tokens == ()
    assert (most_expensive.order, most_expensive.extreme) == ("desc", True)
    assert (cheapest.order, cheapest.extreme) == ("asc", True)
    assert (plural.order, plural.extreme) == ("desc", False)
    assert in_stock.in_stock is True


def test_price_bounds_accept_ranges_units_and_currency() -> None:
    ceiling = parse_search_plan("до 20 000 рублей")
    suffix = parse_search_plan("не дороже 15к")
    floor = parse_search_plan("от 25 000 ₽")
    explicit = parse_search_plan("айфон от 10 000 до 50 тыс")
    hyphen = parse_search_plan("10000-20000")
    budget = parse_search_plan("бюджет до 40 тыс")

    assert (ceiling.min_price, ceiling.max_price) == (None, Decimal("20000"))
    assert suffix.max_price == Decimal("15000")
    assert floor.min_price == Decimal("25000")
    assert (explicit.tokens, explicit.min_price, explicit.max_price) == (
        ("iphone",),
        Decimal("10000"),
        Decimal("50000"),
    )
    assert (hyphen.min_price, hyphen.max_price) == (Decimal("10000"), Decimal("20000"))
    assert budget.max_price == Decimal("40000")


def test_price_intents_filter_and_rank_the_whole_catalogue() -> None:
    assert _names("найди самый дорогой товар в каталоге") == ["MacBook Air 13"]
    assert _names("самый дешёвый товар") == ["Case"]
    assert _names("самый дорогой айфон") == ["Apple iPhone 15 Pro Max 256Gb"]
    assert _names("самый дешёвый iphone") == ["Apple iPhone 15 128Gb Black"]
    assert _names("самый дорогой самсунг") == ["Samsung Galaxy S26"]
    assert _names("самый дорогой ноутбук") == ["MacBook Air 13"]
    assert _names("айфон 15 про макс") == ["Apple iPhone 15 Pro Max 256Gb"]
    assert _names("iphone 15-128") == ["Apple iPhone 15 128Gb Black"]
    assert _names("айфон от 50 до 100 тыс") == ["Apple iPhone 15 128Gb Black"]
    assert _names("до 20000") == ["Phone", "Case"]


def test_search_matches_synonyms_aliases_and_small_typos() -> None:
    assert _names("телефон до 2000") == ["Phone"]
    assert _names("чехол") == ["Case"]
    assert _names("самсунг") == ["Samsung Galaxy S26"]
    assert _names("samsng") == ["Samsung Galaxy S26"]
    assert _names("iphoen 15") == ["Apple iPhone 15 128Gb Black", "Apple iPhone 15 Pro Max 256Gb"]
    assert _names("наушники") == []
    assert _names("найди все товары в каталоге", limit=3) == [
        "Phone",
        "Apple iPhone 15 128Gb Black",
        "Apple iPhone 15 Pro Max 256Gb",
    ]
