"""The store's supplier directory, with each supplier's owner avatar (G1.5)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_query import MARKET
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS


@dataclass(frozen=True, slots=True)
class MarketSupplierFacts:
    """One supplier of the store's directory with its range and terms."""

    id: UUID
    name: str
    city: str
    status: str
    rating: Decimal | None
    contact_name: str
    phone: str
    telegram_username: str
    min_order: int | None
    products: int
    offers: int
    min_price: Decimal | None
    max_price: Decimal | None
    categories: tuple[str, ...]
    updated_at: datetime | None
    avatar_url: str | None = None


async def supplier_directory(
    home: Home, transactions: HomeTransactions, ports: PortDirectory | None
) -> tuple[MarketSupplierFacts, ...]:
    """The real supplier directory: every active supplier that has market rows."""
    async with transactions.begin(TenancyScope(home), read_only=True) as session:
        rows = (
            await session.execute(
                select(
                    MARKET.c.supplier_id,
                    MARKET.c.supplier_name,
                    MARKET.c.supplier_city,
                    MARKET.c.supplier_status,
                    func.max(MARKET.c.supplier_rating),
                    func.max(MARKET.c.supplier_contact_name),
                    func.max(MARKET.c.supplier_phone),
                    func.max(MARKET.c.supplier_telegram_username),
                    func.max(MARKET.c.min_order),
                    func.count(),
                    func.coalesce(func.sum(MARKET.c.offers_count), 0),
                    func.min(MARKET.c.sale_price),
                    func.max(MARKET.c.sale_price),
                    func.array_agg(func.distinct(MARKET.c.category)),
                    func.max(MARKET.c.updated_at),
                )
                .group_by(
                    MARKET.c.supplier_id,
                    MARKET.c.supplier_name,
                    MARKET.c.supplier_city,
                    MARKET.c.supplier_status,
                )
                .order_by(MARKET.c.supplier_name)
            )
        ).all()
        supplier_ids = [row[0] for row in rows]
    avatars: Mapping[UUID, str | None] = (
        await ports.get(ACCOUNT_AVATAR_URLS).urls(home, supplier_ids) if ports is not None else {}
    )
    return tuple(
        MarketSupplierFacts(
            id=row[0],
            name=row[1],
            city=row[2] or "",
            status=row[3],
            rating=row[4],
            contact_name=row[5] or "",
            phone=row[6] or "",
            telegram_username=row[7] or "",
            min_order=row[8],
            products=int(row[9]),
            offers=int(row[10]),
            min_price=row[11],
            max_price=row[12],
            categories=tuple(sorted(row[13] or ())),
            updated_at=row[14],
            avatar_url=avatars.get(row[0]),
        )
        for row in rows
    )
