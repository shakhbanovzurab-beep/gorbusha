"""The catalogue domain: identity, category, places, markup and listings (G1.1)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from gorbusha.features.catalog.domain import (
    NO_MARKUP,
    ListingTerms,
    Markup,
    MarkupKind,
    MarkupOverride,
    MarkupRule,
    MarkupScope,
    Offer,
    OfferPlace,
    PlaceCategory,
    PlaceKind,
    ProductCategory,
    best_offer,
    build_listing,
    category_of,
    country_flag,
    markup_percent,
    normalized_name,
    place_emoji,
    place_key,
    price_with_markup,
    product_key,
    resolve_markup,
    storage_of,
)

AT = datetime(2026, 11, 22, 10, tzinfo=UTC)
DEFAULT_MARKUP = Markup(MarkupKind.PERCENT, Decimal("10"))


def rule(
    scope: MarkupScope,
    target: str,
    *,
    markup: Markup = DEFAULT_MARKUP,
    active: bool = True,
    priority: int = 0,
) -> MarkupRule:
    return MarkupRule(uuid4(), scope, target, markup.kind, markup.value, active, priority)


def offer(price: str, stock: int | None, *, at: datetime = AT, sku: str = "sku") -> Offer:
    return Offer(
        id=uuid4(),
        product_id=uuid4(),
        vendor_id=uuid4(),
        price_list_id=uuid4(),
        price=Decimal(price),
        stock=stock,
        sku=sku,
        place=None,
        uploaded_at=at,
    )


def test_the_product_key_is_brand_and_normalized_name() -> None:
    assert product_key("Samsung", "  Galaxy   S24  ") == "Samsung|galaxy s24"
    assert product_key("Samsung", "Galaxy S24") == product_key("Samsung", " galaxy s24 ")
    assert product_key("Apple", "iPhone 15") != product_key("Samsung", "iPhone 15")


def test_normalized_name_collapses_spaces_and_case() -> None:
    assert normalized_name("  Apple\t iPhone   15 ") == "apple iphone 15"


def test_storage_is_read_from_the_model_name() -> None:
    assert storage_of("iPhone 15 128GB") == "128 GB"
    assert storage_of("iPad Pro 1 TB") == "1 TB"
    assert storage_of("Galaxy S24") is None


@pytest.mark.parametrize(
    ("name", "brand", "expected"),
    [
        ("Galaxy Buds2 Pro", "Samsung", ProductCategory.AUDIO),
        ("Quest 3", "Meta", ProductCategory.VR),
        ("Ray-Ban Meta", "Meta", ProductCategory.GLASSES),
        ("iPhone 15", "Apple", ProductCategory.PHONES),
        ("MacBook Air 13", "Apple", ProductCategory.LAPTOPS),
        ("Mac mini", "Apple", ProductCategory.DESKTOPS),
        ("AirPods Pro", "Apple", ProductCategory.AUDIO),
        ("Watch Series 9", "Apple", ProductCategory.WEARABLES),
        ("iPad Air", "Apple", ProductCategory.TABLETS),
        ("IdeaPad 5", "Lenovo", ProductCategory.LAPTOPS),
        ("Whoop 4.0", "Whoop", ProductCategory.WEARABLES),
        ("Smart Home Hub", "Aqara", ProductCategory.SMART_HOME),
        ("Mystery Box", "NoName", ProductCategory.ACCESSORIES),
    ],
)
def test_the_category_follows_the_owner_rules(
    name: str, brand: str, expected: ProductCategory
) -> None:
    assert category_of(name, brand) is expected


def test_a_place_is_a_country_or_a_category_chip() -> None:
    india = OfferPlace(PlaceKind.COUNTRY, code="IN")
    audio = OfferPlace(PlaceKind.CATEGORY, category=PlaceCategory.AUDIO, emoji="🎧")

    assert country_flag("IN") == "🇮🇳"
    assert country_flag("in") == "🇮🇳"
    assert country_flag("IND") == ""
    assert place_key(india) == "country:IN"
    assert place_key(audio) == "category:audio"
    assert place_key(None) == "none"
    assert place_emoji(india) == "🇮🇳"
    assert place_emoji(audio) == "🎧"


def test_a_country_place_needs_a_two_letter_code() -> None:
    with pytest.raises(ValueError, match="двухбуквенный"):
        OfferPlace(PlaceKind.COUNTRY, code="RUS")


def test_the_override_beats_every_rule() -> None:
    product = "Apple|iphone 15"
    rules = (rule(MarkupScope.PRODUCT, product, markup=Markup(MarkupKind.PERCENT, Decimal("20"))),)

    markup = resolve_markup(
        product, "phones", uuid4(), rules, MarkupOverride(MarkupKind.FIXED, Decimal("500"))
    )

    assert markup == Markup(MarkupKind.FIXED, Decimal("500"), MarkupScope.PRODUCT)


def test_the_narrowest_rule_wins() -> None:
    vendor = uuid4()
    product = "Apple|iphone 15"
    rules = (
        rule(MarkupScope.ALL, "all", markup=Markup(MarkupKind.PERCENT, Decimal("5"))),
        rule(MarkupScope.VENDOR, str(vendor), markup=Markup(MarkupKind.PERCENT, Decimal("7"))),
        rule(MarkupScope.CATEGORY, "phones", markup=Markup(MarkupKind.PERCENT, Decimal("9"))),
        rule(MarkupScope.PRODUCT, product, markup=Markup(MarkupKind.PERCENT, Decimal("11"))),
    )

    assert resolve_markup(product, "phones", vendor, rules).value == Decimal("11")
    assert resolve_markup("other", "phones", vendor, rules).value == Decimal("9")
    assert resolve_markup("other", "audio", vendor, rules).value == Decimal("7")
    assert resolve_markup("other", "audio", None, rules).value == Decimal("5")


def test_priority_breaks_a_tie_inside_one_scope() -> None:
    rules = (
        rule(
            MarkupScope.CATEGORY,
            "phones",
            markup=Markup(MarkupKind.PERCENT, Decimal("10")),
            priority=1,
        ),
        rule(
            MarkupScope.CATEGORY,
            "phones",
            markup=Markup(MarkupKind.PERCENT, Decimal("15")),
            priority=3,
        ),
        rule(
            MarkupScope.CATEGORY,
            "phones",
            markup=Markup(MarkupKind.PERCENT, Decimal("99")),
            active=False,
            priority=9,
        ),
    )

    assert resolve_markup("any", "phones", None, rules).value == Decimal("15")


def test_no_rule_means_no_markup() -> None:
    assert resolve_markup("any", "phones", None, ()) == NO_MARKUP


def test_the_sale_price_is_whole_and_never_negative() -> None:
    percent = Markup(MarkupKind.PERCENT, Decimal("20"))
    fixed = Markup(MarkupKind.FIXED, Decimal("-5000"))

    assert price_with_markup(Decimal("1000"), percent) == Decimal("1200")
    assert price_with_markup(
        Decimal("100"), Markup(MarkupKind.PERCENT, Decimal("20.5"))
    ) == Decimal("150")
    assert price_with_markup(Decimal("1000"), fixed) == Decimal("0")
    assert markup_percent(Decimal("1000"), fixed) == Decimal("-500")
    assert markup_percent(Decimal("0"), percent) == Decimal("0")


def test_a_percent_markup_rounds_up_to_fifty_roubles() -> None:
    three = Markup(MarkupKind.PERCENT, Decimal("3"))
    fixed = Markup(MarkupKind.FIXED, Decimal("125"))
    zero = Markup(MarkupKind.PERCENT, Decimal("0"))

    assert price_with_markup(Decimal("55900"), three) == Decimal("57600")
    assert price_with_markup(Decimal("55500"), three) == Decimal("57200")
    assert price_with_markup(Decimal("10010"), three) == Decimal("10350")
    assert price_with_markup(Decimal("1000"), fixed) == Decimal("1125")
    assert price_with_markup(Decimal("999"), zero) == Decimal("999")


def test_the_best_offer_is_the_cheapest_one_even_before_it_is_in_stock() -> None:
    out = offer("100", 0, at=AT - timedelta(days=1))
    unknown = offer("120", None)
    in_stock = offer("130", 5)

    assert best_offer((out, unknown, in_stock)) == out
    assert best_offer((out,)) == out
    assert best_offer(()) is None


def test_an_in_stock_offer_wins_a_price_tie() -> None:
    preorder = offer("100", 0, at=AT + timedelta(hours=1))
    in_stock = offer("100", 5)

    assert best_offer((preorder, in_stock)) == in_stock


def test_the_listing_takes_the_best_offer_and_its_markup() -> None:
    product = uuid4()
    cheap = offer("1000", 0)
    best = offer("1200", 3, sku="A-1", at=AT + timedelta(hours=1))
    rules = (
        rule(MarkupScope.CATEGORY, "phones", markup=Markup(MarkupKind.PERCENT, Decimal("10"))),
    )

    listing = build_listing(product, "phones", (cheap, best), ListingTerms(rules=rules))

    assert listing is not None
    assert (listing.product_id, listing.best_offer_id) == (product, cheap.id)
    assert (listing.purchase_price, listing.sale_price) == (Decimal("1000"), Decimal("1100"))
    assert (listing.stock, listing.sku, listing.category) == (3, "sku", "phones")
    assert listing.updated_at == best.uploaded_at
    assert listing.currency == "RUB"


def test_a_product_without_offers_has_no_listing() -> None:
    assert build_listing(uuid4(), "phones", ()) is None
