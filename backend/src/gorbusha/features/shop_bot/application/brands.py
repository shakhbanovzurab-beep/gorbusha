"""Brand labels used to split the Telegram catalogue Excel export by brand."""

import re
from typing import Final

from gorbusha.features.shop_bot.application.catalog import ShopProduct

BRAND_PATTERNS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (
        re.compile(r"\b(?:apple|iphone|macbook|ipad|airpods|apple\s+watch)\b", re.I),
        "Apple",
    ),
    (re.compile(r"\b(?:samsung|galaxy)\b", re.I), "Samsung"),
    (re.compile(r"\b(?:xiaomi|redmi|poco)\b", re.I), "Xiaomi"),
    (re.compile(r"\bhuawei\b", re.I), "Huawei"),
    (re.compile(r"\bhonor\b", re.I), "Honor"),
    (re.compile(r"\b(?:google|pixel)\b", re.I), "Google"),
    (re.compile(r"\boneplus\b", re.I), "OnePlus"),
    (re.compile(r"\bdyson\b", re.I), "Dyson"),
    (re.compile(r"\bdji\b", re.I), "DJI"),
    (re.compile(r"\bgarmin\b", re.I), "Garmin"),
    (re.compile(r"\bmeta\b", re.I), "Meta"),
    (re.compile(r"\bwhoop\b", re.I), "Whoop"),
)


def brand_of(product: ShopProduct) -> str:
    """The product brand for an Excel sheet; a store row without brand uses its name."""
    explicit = product.brand.strip()
    if explicit:
        return explicit
    for pattern, brand in BRAND_PATTERNS:
        if pattern.search(product.name.strip()):
            return brand
    return "Другое"
