"""One rule for the retail prices of many goods, worked out by the server and never by a model."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from gorbusha.features.inventory.domain.products import ZERO, AssortmentItem

HUNDRED = Decimal(100)
KOPECK = Decimal("0.01")


class PriceRuleKind(StrEnum):
    """What a new retail price is counted from."""

    PERCENT = "percent"
    AMOUNT = "amount"
    OVER_COST = "over_cost"


@dataclass(frozen=True, slots=True)
class PriceRule:
    """A percent or a sum on top of today's price, or a percent over the unit cost."""

    kind: PriceRuleKind
    value: Decimal
    # Шаг округления в рублях; None — до копейки.
    step: Decimal | None = None

    def price_of(self, item: AssortmentItem) -> Decimal | None:
        """The good's new price, or None when it has nothing to count from or ends at zero."""
        base = item.purchase_price if self.kind is PriceRuleKind.OVER_COST else item.retail_price
        if base is None:
            return None
        if self.kind is PriceRuleKind.AMOUNT:
            raw = base + self.value
        else:
            raw = base * (HUNDRED + self.value) / HUNDRED
        step = self.step or KOPECK
        price = ((raw / step).to_integral_value(rounding=ROUND_HALF_UP) * step).quantize(KOPECK)
        return price if price > ZERO else None
