"""Writing the frozen new values of many goods in one pass over the store's rows."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.application.position_edit import set_price_rule
from gorbusha.features.inventory.application.product_rows import settings_row
from gorbusha.features.inventory.application.supply_rows import decision_rows
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.inventory.infrastructure.supply_records import StoreSupplyGood


async def write_frozen_goods(
    session: AsyncSession, org_id: UUID, entries: Sequence[Mapping[str, object]], now: datetime
) -> tuple[int, int]:
    """Set each entry's `category` and `retail_price`; how many goods were found and changed.

    An entry names a good by its `row`, or a bought one by its `product_id`: a bought good
    without settings of its own gets them. A `supply` SKU names a position that meets the
    suppliers' goods (ADR 0125): its category and its `markup_percent` belong to the position.
    A value the entry lacks stays as it is.
    """
    rows = await _StoreRows.read(session, org_id, now)
    decisions = await decision_rows(
        session, org_id, [str(entry["supply"]) for entry in entries if entry.get("supply")], now
    )
    found = changed = 0
    for entry in entries:
        decided = bool(entry.get("supply")) and _decide(decisions.edit(str(entry["supply"])), entry)
        product = rows.named_by(entry)
        if product is None and not entry.get("supply"):
            continue
        found += 1
        written = product is not None and _write_values(product, entry)
        if product is not None and written:
            product.updated_at = now
        changed += written or decided
    await session.flush()
    return found, changed


@dataclass(frozen=True, slots=True)
class _StoreRows:
    """The store's rows as the entries name them."""

    session: AsyncSession
    org_id: UUID
    now: datetime
    by_id: dict[UUID, StoreProduct]
    by_product: dict[UUID, StoreProduct]

    @classmethod
    async def read(cls, session: AsyncSession, org_id: UUID, now: datetime) -> _StoreRows:
        """Every row of the store."""
        products = list(
            await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id))
        )
        return cls(
            session, org_id, now,
            by_id={row.id: row for row in products},
            by_product={row.product_id: row for row in products if row.product_id is not None},
        )  # fmt: skip

    def named_by(self, entry: Mapping[str, object]) -> StoreProduct | None:
        """The entry's row; a bought good without settings of its own gets them."""
        raw_row, raw_product = entry.get("row"), entry.get("product_id")
        product = self.by_id.get(UUID(str(raw_row))) if raw_row else None
        if product is not None or not raw_product:
            return product
        product_id = UUID(str(raw_product))
        product = self.by_product.get(product_id)
        if product is None:
            product = settings_row(self.org_id, product_id, self.now)
            self.session.add(product)
            self.by_product[product_id] = product
        return product


def _decide(decision: StoreSupplyGood, entry: Mapping[str, object]) -> bool:
    """Write the entry into the position's own decisions."""
    before = (decision.category, decision.retail_price, decision.markup_value)
    category, price, markup = (
        entry.get(name) for name in ("category", "retail_price", "markup_percent")
    )
    if category is not None:
        decision.category = str(category)
    if markup is not None:
        set_price_rule(decision, (), None, Decimal(str(markup)))
    elif price is not None and not (entry.get("row") or entry.get("product_id")):
        set_price_rule(decision, (), Decimal(str(price)), None)
    return (decision.category, decision.retail_price, decision.markup_value) != before


def _write_values(product: StoreProduct, entry: Mapping[str, object]) -> bool:
    before = (product.category, product.retail_price)
    category, price = entry.get("category"), entry.get("retail_price")
    if category is not None:
        product.category = str(category)
    if entry.get("markup_percent") is not None:
        product.retail_price = None
    elif price is not None:
        product.retail_price = Decimal(str(price))
    return (product.category, product.retail_price) != before
