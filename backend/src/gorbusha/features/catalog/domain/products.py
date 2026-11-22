"""Product identity: the key two vendors' price lists meet under (G1).

The key is the brand and the normalized name: trim, collapse whitespace, lowercase. Two
offers of the same product from different lists become one catalogue row; storage stays a
separate attribute so "iPhone 15 128 GB" and "iPhone 15 256 GB" remain different rows.
"""

import re

WHITESPACE = re.compile(r"\s+")
STORAGE = re.compile(r"\b(\d{1,4})\s*(gb|tb)\b", re.IGNORECASE)


def normalized_name(name: str) -> str:
    """Trim, collapse whitespace and lowercase: the name as the key sees it."""
    return WHITESPACE.sub(" ", name.strip()).casefold()


def product_key(brand: str, name: str) -> str:
    """Brand and normalized name; the same product from two vendors gets one key."""
    return f"{brand.strip()}|{normalized_name(name)}"


def storage_of(name: str) -> str | None:
    """The storage in a model name, normalized to `128 GB` or `1 TB`, or None."""
    match = STORAGE.search(name)
    if match is None:
        return None
    return f"{int(match.group(1))} {match.group(2).upper()}"
