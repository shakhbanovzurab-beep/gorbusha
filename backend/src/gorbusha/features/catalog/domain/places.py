"""Where an offer comes from: a country or a supplier's own category chip (G1).

A country is a two-letter ISO code; a category is one of the supplier's chips with an
emoji. Both are shown before the price and are filters in the catalogue and the market.
"""

from dataclasses import dataclass
from enum import StrEnum


class PlaceKind(StrEnum):
    """How the supplier marks an offer's origin."""

    COUNTRY = "country"
    CATEGORY = "category"


class PlaceCategory(StrEnum):
    """The supplier's own chips; they are not the product category."""

    AUDIO = "audio"
    GLASSES = "glasses"
    WATCH = "watch"
    MOUSE = "mouse"
    PEN = "pen"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class OfferPlace:
    """A country code or a category chip, with the emoji a chip shows."""

    kind: PlaceKind
    code: str | None = None
    category: PlaceCategory | None = None
    emoji: str = ""

    def __post_init__(self) -> None:
        if self.kind is PlaceKind.COUNTRY:
            if self.code is None or len(self.code) != 2 or not self.code.isalpha():
                message = "страна оффера — двухбуквенный код ISO"
                raise ValueError(message)
        elif self.category is None:
            message = "категория оффера не названа"
            raise ValueError(message)


def country_flag(code: str) -> str:
    """The flag emoji for a two-letter code: `IN` → 🇮🇳; empty for anything else."""
    letters = list(code.upper())
    if len(letters) != 2 or not all("A" <= letter <= "Z" for letter in letters):
        return ""
    return "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in letters)


def place_key(place: OfferPlace | None) -> str:
    """A stable key for filters: `country:IN`, `category:audio` or `none`."""
    if place is None:
        return "none"
    if place.kind is PlaceKind.COUNTRY:
        return f"country:{(place.code or '').upper()}"
    category = "" if place.category is None else place.category.value
    return f"category:{category}"


def place_emoji(place: OfferPlace | None) -> str:
    """The flag for a country, the supplier's emoji for a category, empty for none."""
    if place is None:
        return ""
    if place.kind is PlaceKind.COUNTRY:
        return country_flag(place.code or "")
    return place.emoji


def stored_place_key(kind: str | None, code: str | None, emoji: str | None) -> str:
    """The offer's place as its row keeps it: `country:KZ`, the category emoji, or `none`."""
    if kind == PlaceKind.COUNTRY.value and code:
        return f"country:{code.upper()}"
    if kind == PlaceKind.CATEGORY.value and emoji:
        return f"category:{emoji}"
    return "none"


def offer_place_key(place: OfferPlace | None) -> str:
    """The same key for a domain offer, so a preference matches after any import."""
    if place is None:
        return "none"
    if place.kind is PlaceKind.COUNTRY:
        return f"country:{(place.code or '').upper()}"
    return f"category:{place.emoji}"
