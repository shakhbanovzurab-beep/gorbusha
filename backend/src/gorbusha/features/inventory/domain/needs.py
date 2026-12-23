"""What the store has to buy because its buyers have already asked for it (ADR 0125).

Goods sold on demand are bought after the buyer's order. A need is the units buyers ordered,
paid or not, that neither the store's shelf nor a purchase on its way or in the draft covers.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from gorbusha.features.inventory.domain.supply import Listing


@dataclass(frozen=True, slots=True)
class NeedLine:
    """How many units of which country to take from one supplier."""

    supplier_id: UUID
    supplier_name: str
    product_id: UUID
    # Страна строки заказа; пусто — поставщик её не назвал.
    country: str
    name: str
    price: Decimal
    quantity: int


@dataclass(frozen=True, slots=True)
class Need:
    """One good to buy: how much, from whom, and what nobody has."""

    sku: str
    name: str
    country: str
    quantity: int
    lines: tuple[NeedLine, ...]
    # Столько единиц сейчас нет ни у одного поставщика.
    missing: int


@dataclass(frozen=True, slots=True)
class Demand:
    """The units of one good on every side of the trade."""

    # Заявки покупателей, которые ещё не оплачены.
    pending: int
    # Свои единицы; меньше нуля — оплачено больше, чем было.
    balance: int
    incoming: int
    drafted: int

    @property
    def uncovered(self) -> int:
        """The units still to buy."""
        return max(0, self.pending - self.balance - self.incoming - self.drafted)


def shared_out(quantity: int, listings: Sequence[Listing]) -> tuple[tuple[NeedLine, ...], int]:
    """The units over the suppliers in their order of choice, and what is left without one."""
    left = quantity
    lines: list[NeedLine] = []
    for item in listings:
        part = min(left, item.available)
        if part <= 0:
            continue
        left -= part
        lines.append(
            NeedLine(
                supplier_id=item.supplier_id,
                supplier_name=item.supplier_name,
                product_id=item.product_id,
                country=item.place,
                name=item.name,
                price=item.price,
                quantity=part,
            )
        )
    return tuple(lines), left


def total_of(needs: Iterable[Need]) -> Decimal:
    """What the needs cost at the suppliers' prices."""
    return sum((line.price * line.quantity for need in needs for line in need.lines), Decimal(0))
