"""The open catalogue's flat reads over the market views: stock, prices and suppliers."""

from http import HTTPStatus
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import func, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.market_query import MARKET, MARKET_OFFER
from gorbusha.features.catalog.application.open_cursors import (
    id_cursor,
    id_position,
    named_cursor,
    named_position,
)
from gorbusha.features.catalog.contracts.open import OpenPrice, OpenStock, OpenSupplier

MAX_LIMIT = 200


class OpenMarketRows:
    """Stock, purchase prices and the supplier directory, read by an external key."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def stock(self, org_id: UUID, kind: str, skus: tuple[str, ...]) -> tuple[OpenStock, ...]:
        """The stock of the requested SKUs, the cheapest listing of each."""
        wanted = tuple(dict.fromkeys(sku.strip() for sku in skus if sku.strip()))
        if not wanted:
            return ()
        conditions: list[Any] = [MARKET.c.sku.in_(wanted)]
        if kind == "supplier":
            conditions.append(MARKET.c.supplier_id == org_id)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = (
                await session.execute(
                    select(MARKET.c.sku, MARKET.c.stock, MARKET.c.updated_at)
                    .where(*conditions)
                    .order_by(MARKET.c.sale_price, MARKET.c.listing_id)
                )
            ).all()
        found: dict[str, OpenStock] = {}
        for sku, stock, updated_at in rows:
            if sku not in found:
                found[sku] = OpenStock(sku, stock, updated_at)
        return tuple(found[sku] for sku in wanted if sku in found)

    async def prices(
        self, org_id: UUID, kind: str, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenPrice, ...], str | None]:
        """The supplier's own purchase prices; a store never reads them (inv-8)."""
        if kind != "supplier":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        size = max(1, min(limit, MAX_LIMIT))
        conditions: list[Any] = [MARKET_OFFER.c.supplier_id == org_id]
        after = id_position(cursor)
        if after is not None:
            conditions.append(MARKET_OFFER.c.offer_id > after)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = (
                await session.execute(
                    select(
                        MARKET_OFFER.c.sku,
                        MARKET_OFFER.c.price,
                        MARKET_OFFER.c.supplier_id,
                        MARKET_OFFER.c.uploaded_at,
                        MARKET_OFFER.c.offer_id,
                    )
                    .where(*conditions)
                    .order_by(MARKET_OFFER.c.offer_id)
                    .limit(size + 1)
                )
            ).all()
        extra = len(rows) > size
        rows = rows[:size]
        items = tuple(
            OpenPrice(row.sku, row.price, row.supplier_id, row.uploaded_at) for row in rows
        )
        return items, id_cursor(rows[-1].offer_id) if extra and rows else None

    async def suppliers(
        self, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenSupplier, ...], str | None]:
        """The suppliers present on the market, by name."""
        size = max(1, min(limit, MAX_LIMIT))
        distinct = (
            select(
                MARKET.c.supplier_id,
                func.min(MARKET.c.supplier_name).label("supplier_name"),
                func.min(MARKET.c.supplier_city).label("supplier_city"),
                func.min(MARKET.c.supplier_rating).label("supplier_rating"),
                func.min(MARKET.c.min_order).label("min_order"),
            )
            .group_by(MARKET.c.supplier_id)
            .subquery("suppliers")
        )
        conditions: list[Any] = []
        after = named_position(cursor)
        if after is not None:
            name, supplier_id = after
            conditions.append(
                sa.or_(
                    distinct.c.supplier_name > name,
                    sa.and_(distinct.c.supplier_name == name, distinct.c.supplier_id > supplier_id),
                )
            )
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            rows = (
                await session.execute(
                    select(distinct)
                    .where(*conditions)
                    .order_by(distinct.c.supplier_name, distinct.c.supplier_id)
                    .limit(size + 1)
                )
            ).all()
        extra = len(rows) > size
        rows = rows[:size]
        items = tuple(
            OpenSupplier(
                row.supplier_id,
                row.supplier_name,
                row.supplier_city,
                row.supplier_rating,
                row.min_order,
            )
            for row in rows
        )
        return items, named_cursor(rows[-1].supplier_name, rows[-1].supplier_id) if extra else None
