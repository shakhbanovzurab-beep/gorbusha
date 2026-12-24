"""Editing the lines of a sale that still waits for payment (ADR 0129)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.contracts.origin import SALE_ORIGINS
from gorbusha.features.sales.contracts.prices import STORE_PRICES, ProductPriceChange, price_key
from gorbusha.features.sales.domain.sales import SaleLine, SaleStatus, cost_of, total_of
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem

# Столько же строк принимает заявка бота, собранная из файла Excel.
MAX_LINES = 1000
MAX_TOTAL = Decimal("999999999999.99")
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class KeptLine:
    """A line the sale already has, with the quantity it should have now."""

    line_id: UUID
    quantity: int


@dataclass(frozen=True, slots=True)
class AddedLine:
    """A good of the store's assortment to add; its price comes from the assortment."""

    sku: str
    name: str
    quantity: int


@dataclass(frozen=True, slots=True)
class Composition:
    """Everything the sale should consist of; a line left out is removed."""

    kept: tuple[KeptLine, ...]
    added: tuple[AddedLine, ...]


async def rewrite_lines(
    session: AsyncSession, ports: PortDirectory, sale: Sale, wanted: Composition
) -> bool:
    """Give the sale these lines and its origin the same ones; False when nothing differs.

    The caller holds the account's trade lock and the sale's row. The lines get new ids, so an
    edit made from a stale screen is refused instead of overwriting a newer one.
    """
    if sale.status != SaleStatus.PENDING.value:
        raise AppError("sale_not_editable", HTTPStatus.CONFLICT)
    current = {
        line.id: line
        for line in await session.scalars(
            select(SaleItem)
            .where(SaleItem.sale_id == sale.id)
            .order_by(SaleItem.created_at, SaleItem.id)
        )
    }
    quantities = _quantities(wanted, current)
    if not wanted.added and quantities == {key: line.quantity for key, line in current.items()}:
        return False
    kept = tuple(_kept(line, quantities[key]) for key, line in current.items() if key in quantities)
    lines = (*kept, *await _added(session, ports, sale.org_id, wanted.added, kept))
    if total_of(lines) > MAX_TOTAL or cost_of(lines) > MAX_TOTAL:
        raise AppError("sale_items_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    await _write(session, sale, lines)
    if sale.external_id:
        for origin in ports.all(SALE_ORIGINS):
            await origin.sale_edited(session, sale.org_id, sale.external_id, lines)
    log.info("Состав продажи изменён", sale_id=str(sale.id), lines=len(lines))
    return True


def _quantities(wanted: Composition, current: dict[UUID, SaleItem]) -> dict[UUID, int]:
    """The wanted quantity of every kept line; a line the sale no longer has is a conflict."""
    quantities = {line.line_id: line.quantity for line in wanted.kept}
    count = len(wanted.kept) + len(wanted.added)
    if len(quantities) != len(wanted.kept) or not 1 <= count <= MAX_LINES:
        raise AppError("sale_items_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if not quantities.keys() <= current.keys():
        raise AppError("sale_changed", HTTPStatus.CONFLICT)
    return quantities


def _kept(line: SaleItem, quantity: int) -> SaleLine:
    return SaleLine(line.sku, line.name, quantity, line.price, line.cost)


async def _added(
    session: AsyncSession,
    ports: PortDirectory,
    org_id: UUID,
    added: tuple[AddedLine, ...],
    kept: Iterable[SaleLine],
) -> tuple[SaleLine, ...]:
    """The new lines at the store's prices as this transaction sees them."""
    if not added:
        return ()
    taken = {price_key(line.sku) for line in kept}
    prices = {
        price_key(item.sku): item for item in await ports.get(STORE_PRICES).current(session, org_id)
    }
    lines: list[SaleLine] = []
    for item in added:
        key = price_key(item.sku)
        price = prices.get(key)
        if not key or price is None:
            raise AppError("sale_product_unknown", HTTPStatus.UNPROCESSABLE_ENTITY)
        if key in taken:
            raise AppError("sale_items_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        taken.add(key)
        lines.append(_priced(item, price))
    return tuple(lines)


def _priced(item: AddedLine, price: ProductPriceChange) -> SaleLine:
    cost = Decimal(0) if price.purchase_price is None else price.purchase_price
    return SaleLine(price.sku.strip(), item.name.strip(), item.quantity, price.retail_price, cost)


async def _write(session: AsyncSession, sale: Sale, lines: tuple[SaleLine, ...]) -> None:
    await session.execute(delete(SaleItem).where(SaleItem.sale_id == sale.id))
    session.add_all(
        SaleItem(
            id=new_id(),
            sale_id=sale.id,
            org_id=sale.org_id,
            sku=line.sku,
            name=line.name,
            quantity=line.quantity,
            price=line.price,
            cost=line.cost,
            created_at=sale.occurred_at,
        )
        for line in lines
    )
    sale.total = total_of(lines)
    sale.cost = cost_of(lines)
    sale.margin = sale.total - sale.cost
    sale.updated_at = datetime.now(UTC)
    await session.flush()
