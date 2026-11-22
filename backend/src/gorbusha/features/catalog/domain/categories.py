"""The one catalogue of a supplier: products merged across vendors' price lists (G1).

A product is identified by its brand and normalized name; its category is derived from the
name and brand because a price list has no category column. The rules follow the owner's
three price lists: brand sheets name models without repeating the brand, Apple's lines are
recognizable by their first word, and Meta mixes VR headsets with Ray-Ban glasses.
"""

from collections.abc import Callable
from enum import StrEnum
from typing import Final

Text = tuple[str, str]
Predicate = Callable[[Text], bool]


class ProductCategory(StrEnum):
    """What a product is, for filters, markup rules and the store market."""

    PHONES = "phones"
    LAPTOPS = "laptops"
    WEARABLES = "wearables"
    TABLETS = "tablets"
    GLASSES = "glasses"
    AUDIO = "audio"
    DESKTOPS = "desktops"
    ACCESSORIES = "accessories"
    VR = "vr"
    SMART_HOME = "smart_home"


PHONE_BRANDS = frozenset({"samsung", "honor", "oneplus", "xiaomi", "google"})
LAPTOP_BRANDS = frozenset({"lenovo", "hp"})


def category_of(name: str, brand: str) -> ProductCategory:
    """The category of a product from its name and brand; the order of the rules matters."""
    text = (name.casefold(), brand.strip().casefold())
    for matches, category in _RULES:
        if matches(text):
            return category
    return ProductCategory.ACCESSORIES


def _whoop(text: Text) -> bool:
    return text[1] == "whoop"


def _quest(text: Text) -> bool:
    return "quest" in text[0]


def _meta(text: Text) -> bool:
    return text[1] == "meta"


def _audio(text: Text) -> bool:
    return _has(text[0], ("airpods", "buds", "headphone", "speaker", "homepod"))


def _wearable(text: Text) -> bool:
    return _has(text[0], ("watch", "band", "fitbit", "series", "galaxy fit"))


def _tablet(text: Text) -> bool:
    return _has(text[0], ("ipad", "idea tab", "tab ", "tablet", "matepad"))


def _laptop_brand(text: Text) -> bool:
    return text[1] in LAPTOP_BRANDS


def _laptop(text: Text) -> bool:
    return _has(text[0], ("macbook", "omnibook", "ideapad", "legion", "notebook", "laptop"))


def _desktop(text: Text) -> bool:
    return text[0].startswith("mac ") or _has(
        text[0], ("mac mini", "mac studio", "imac", "desktop")
    )


def _smart_home(text: Text) -> bool:
    return _has(text[0], ("air fryer", "fryer", "smart home", "vacuum", "purifier"))


def _apple(text: Text) -> bool:
    return text[1] == "apple"


def _apple_phone(text: Text) -> bool:
    return _apple(text) and text[0].startswith("iphone")


def _phone_brand(text: Text) -> bool:
    return text[1] in PHONE_BRANDS


_RULES: Final[tuple[tuple[Predicate, ProductCategory], ...]] = (
    (_whoop, ProductCategory.WEARABLES),
    (_quest, ProductCategory.VR),
    (_meta, ProductCategory.GLASSES),
    (_audio, ProductCategory.AUDIO),
    (_wearable, ProductCategory.WEARABLES),
    (_tablet, ProductCategory.TABLETS),
    (_laptop_brand, ProductCategory.LAPTOPS),
    (_laptop, ProductCategory.LAPTOPS),
    (_desktop, ProductCategory.DESKTOPS),
    (_smart_home, ProductCategory.SMART_HOME),
    (_apple_phone, ProductCategory.PHONES),
    (_apple, ProductCategory.ACCESSORIES),
    (_phone_brand, ProductCategory.PHONES),
)


def _has(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in words)
