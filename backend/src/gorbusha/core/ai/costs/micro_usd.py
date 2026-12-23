"""Money of model calls in whole micro-USD, the unit of the counters and the metrics."""

from decimal import ROUND_CEILING, Decimal
from typing import Final

MICRO: Final = Decimal(1_000_000)


def micro_usd(amount: Decimal) -> int:
    """Whole micro-USD, rounded up: a reservation never under-counts."""
    return int((amount * MICRO).to_integral_value(rounding=ROUND_CEILING))
