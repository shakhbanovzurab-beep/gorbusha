"""The store's markup and the retail price it gives (G11.2)."""

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Final

ZERO: Final = Decimal("0")
WHOLE: Final = Decimal("1")
PRICE_STEP: Final = Decimal("50")


class MarkupKind(StrEnum):
    """How the store marks a purchase up: a share or a fixed sum."""

    PERCENT = "percent"
    FIXED = "fixed"


@dataclass(frozen=True, slots=True)
class StoreMarkup:
    """The store's own markup over the purchase price, before the retail price."""

    kind: MarkupKind
    value: Decimal


def price_with_markup(purchase: Decimal, markup: StoreMarkup) -> Decimal:
    """The retail price: percent rounds up to 50 roubles, fixed is a whole non-negative rouble."""
    if markup.kind is MarkupKind.PERCENT:
        raw = purchase * (Decimal("1") + markup.value / Decimal("100"))
        if markup.value > ZERO:
            rounded = (raw / PRICE_STEP).to_integral_value(rounding=ROUND_CEILING) * PRICE_STEP
        else:
            rounded = raw.quantize(WHOLE, rounding=ROUND_HALF_UP)
    else:
        rounded = (purchase + markup.value).quantize(WHOLE, rounding=ROUND_HALF_UP)
    return max(ZERO, rounded)


def own_price(
    retail: Decimal | None, purchase: Decimal | None, markup: StoreMarkup | None
) -> Decimal | None:
    """The price a good keeps for itself, or None when it is what the markup gives anyway.

    A card is saved with the price it showed. Keeping that number would freeze the good: the
    next markup or price list would no longer move it.
    """
    if retail is None or purchase is None or markup is None:
        return retail
    return None if price_with_markup(purchase, markup) == retail else retail


def retail_after_purchase(
    retail: Decimal | None, purchase: Decimal | None, markup: StoreMarkup | None
) -> Decimal | None:
    """A new purchase price returns the good to the markup; without one its price stays."""
    return retail if purchase is None or markup is None else None
