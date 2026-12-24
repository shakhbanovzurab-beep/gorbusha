"""The one catalogue of a supplier: products merged across vendors' price lists (G1).

A product is identified by its brand and normalized name; its category is derived from the
name and brand: a supplier's own groups are its own words (`source_groups`), not a type. The
name is read by `product_types`; a brand that makes one kind of goods decides what is left,
because brand sheets name models without repeating the brand.
"""

from enum import StrEnum
from typing import Final

from gorbusha.features.catalog.domain.product_types import read_type
from gorbusha.features.catalog.domain.type_words import ACCESSORY_TYPES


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


# Чего нет в таблице — камера, консоль, монитор, — у рынка пока идёт аксессуаром.
_BY_TYPE: Final = {
    "phone": ProductCategory.PHONES,
    "tablet": ProductCategory.TABLETS,
    "laptop": ProductCategory.LAPTOPS,
    "desktop": ProductCategory.DESKTOPS,
    "watch": ProductCategory.WEARABLES,
    "band": ProductCategory.WEARABLES,
    "wearables": ProductCategory.WEARABLES,
    "headphones": ProductCategory.AUDIO,
    "speaker": ProductCategory.AUDIO,
    "audio": ProductCategory.AUDIO,
    "glasses": ProductCategory.GLASSES,
    "vr": ProductCategory.VR,
    "vacuum": ProductCategory.SMART_HOME,
    "hair": ProductCategory.SMART_HOME,
    "climate": ProductCategory.SMART_HOME,
    "kitchen": ProductCategory.SMART_HOME,
    "home": ProductCategory.SMART_HOME,
    "smart_home": ProductCategory.SMART_HOME,
}
_BY_BRAND: Final = {
    **dict.fromkeys(("samsung", "honor", "oneplus", "xiaomi", "google"), ProductCategory.PHONES),
    **dict.fromkeys(("lenovo", "hp"), ProductCategory.LAPTOPS),
    "whoop": ProductCategory.WEARABLES,
    "meta": ProductCategory.GLASSES,
}


def category_of(name: str, brand: str) -> ProductCategory:
    """The category of a product: its type, else what its brand mostly makes."""
    kind = read_type(name).kind
    if kind in ACCESSORY_TYPES:
        return ProductCategory.ACCESSORIES
    if kind:
        return _BY_TYPE.get(kind, ProductCategory.ACCESSORIES)
    return _BY_BRAND.get(brand.strip().casefold(), ProductCategory.ACCESSORIES)
