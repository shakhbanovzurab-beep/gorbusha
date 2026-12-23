"""Which goods are one product for a showcase: model, memory, colour and country."""

import pytest

from gorbusha.features.catalog.application.market_supply import MarketSupplyReader
from gorbusha.features.catalog.domain.supply import good_keys

SUPPLIER = good_keys("Apple", "iPhone 18 Pro 256GB Black", "256 GB", "black", "IT")


@pytest.mark.parametrize(
    ("name", "memory", "color", "country"),
    [
        ("Apple iPhone 18 Pro 256Gb Black", "", "", "Италия"),
        ("Apple iPhone 18 Pro 256Gb Black", "", "", "italy"),
        ("Apple iPhone 18 Pro 256Gb Black", "", "", "🇮🇹"),
        ("Apple iPhone 18 Pro 256Gb Black", "", "", "it"),
        ("Apple iPhone 18 Pro 256Gb Black 🇮🇹", "", "", ""),
        ("iPhone 18 Pro Italy", "256 ГБ", "Чёрный", ""),
        ("iPhone 18 Pro (Италия) чёрный", "256", "", ""),
    ],
)
def test_a_store_s_spelling_of_the_same_good_meets_the_supplier_s(
    name: str, memory: str, color: str, country: str
) -> None:
    assert good_keys("", name, memory, color, country) == SUPPLIER


@pytest.mark.parametrize(
    ("name", "country"),
    [
        ("Apple iPhone 18 Pro 256Gb Black", "Япония"),
        ("Apple iPhone 18 Pro 256Gb Black", ""),
        ("Apple iPhone 18 Pro 512Gb Black", "Италия"),
        ("Apple iPhone 18 Pro Max 256Gb Black", "Италия"),
        ("Apple iPhone 18 Pro 256Gb White", "Италия"),
        ("Apple iPhone 18 256Gb Black", "Италия"),
    ],
)
def test_another_country_model_memory_or_colour_is_another_good(name: str, country: str) -> None:
    found = good_keys("", name, "", "", country)
    assert found is not None
    assert SUPPLIER is not None
    assert found[1] != SUPPLIER[1]


def test_a_missing_country_still_names_the_model() -> None:
    found = MarketSupplyReader().identify("Apple iPhone 18 Pro 256Gb Black")
    assert found is not None
    assert SUPPLIER is not None
    assert (found.model, found.country) == (SUPPLIER[0], "")


def test_a_name_without_a_brand_is_compared_with_nothing() -> None:
    assert MarketSupplyReader().identify("Чехол силиконовый") is None


def test_a_two_letter_model_is_not_a_country() -> None:
    phone = good_keys("", "Apple iPhone SE 128Gb Black", "", "", "")
    assert phone is not None
    assert phone[2] == ""
