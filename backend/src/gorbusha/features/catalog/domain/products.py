"""Product identity: the key two vendors' price lists meet under (G1).

The key is the brand and the normalized name: trim, collapse whitespace, lowercase. Two
offers of the same product from different lists become one catalogue row; storage stays a
separate attribute so "iPhone 15 128 GB" and "iPhone 15 256 GB" remain different rows.

A supplier also sells two articles under one name in one country, told apart only by the SKU:
two configurations of a laptop at two prices. The first keeps the plain key; the key of each
other one ends with its SKU, so that both stay in the catalogue with their own price and stock.
"""

import re

WHITESPACE = re.compile(r"\s+")
VARIANT_MARK = "|#"
STORAGE = re.compile(r"\b(\d{1,4})\s*(gb|tb)\b", re.IGNORECASE)


def normalized_name(name: str) -> str:
    """Trim, collapse whitespace and lowercase: the name as the key sees it."""
    return WHITESPACE.sub(" ", name.strip()).casefold()


def product_key(brand: str, name: str) -> str:
    """Brand and normalized name; the same product from two vendors gets one key."""
    return f"{brand.strip()}|{normalized_name(name)}"


def variant_key(key: str, sku: str) -> str:
    """The key of another article sold under the same name in the same country."""
    return f"{key}{VARIANT_MARK}{normalized_name(sku)}"


def renamed_key(key: str, old: tuple[str, str], new: tuple[str, str]) -> str:
    """The key after a change of brand and name; an article keeps the SKU that sets it apart."""
    article = key.removeprefix(product_key(*old))
    kept = article if article != key and article.startswith(VARIANT_MARK) else ""
    return f"{product_key(*new)}{kept}"


def storage_of(name: str) -> str | None:
    """The storage in a model name, normalized to `128 GB` or `1 TB`, or None."""
    match = STORAGE.search(name)
    if match is None:
        return None
    return f"{int(match.group(1))} {match.group(2).upper()}"
