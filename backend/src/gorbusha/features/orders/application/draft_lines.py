"""The lines of a draft: their quotes, their merging and the facts they are read as (G2.2)."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.contracts.market import MarketQuote, MarketStock
from gorbusha.features.orders.application.draft_facts import AddLine, DraftFacts, DraftItemFacts
from gorbusha.features.orders.domain.orders import clamps_quantity
from gorbusha.features.orders.infrastructure.records import OrderDraft, OrderDraftItem

# Поставщик, товар и страна: одна строка черновика и одна цена.
type LineKey = tuple[UUID, UUID, str | None]


async def line_quotes(
    market: MarketStock, lines: Sequence[AddLine]
) -> Mapping[LineKey, MarketQuote]:
    """The current quote of every line from its country; a line nobody offers is absent."""
    products: dict[UUID, set[UUID]] = {}
    for line in lines:
        products.setdefault(line.supplier_id, set()).add(line.product_id)
    listings = {
        (supplier_id, product_id): quote
        for supplier_id, product_ids in products.items()
        for product_id, quote in (await market.quotes(supplier_id, tuple(product_ids))).items()
    }
    found: dict[LineKey, MarketQuote] = {}
    for line in lines:
        listing = listings.get((line.supplier_id, line.product_id))
        quote = None if listing is None else listing.from_country(line.country)
        if quote is not None:
            found[(line.supplier_id, line.product_id, line.country)] = quote
    return found


async def put_lines(
    session: AsyncSession,
    draft: OrderDraft,
    lines: Sequence[AddLine],
    quotes: Mapping[LineKey, MarketQuote],
) -> None:
    """Add the lines at their quotes; a line already in the draft grows and takes the new price."""
    existing = {
        (item.supplier_org_id, item.product_id, item.country): item
        for item in await session.scalars(
            select(OrderDraftItem).where(OrderDraftItem.draft_id == draft.id)
        )
    }
    for line in lines:
        key = (line.supplier_id, line.product_id, line.country)
        quote = quotes.get(key)
        if quote is None:
            raise AppError(
                "listing_not_found",
                HTTPStatus.NOT_FOUND,
                params={"product_id": str(line.product_id)},
            )
        item = existing.get(key)
        quantity = clamps_quantity(line.quantity)
        if item is not None:
            item.quantity = clamps_quantity(item.quantity + quantity)
            item.price = quote.price
            item.name = quote.name
            item.sku = quote.sku
            item.updated_at = datetime.now(UTC)
            continue
        item = OrderDraftItem(
            id=new_id(),
            org_id=draft.org_id,
            draft_id=draft.id,
            supplier_org_id=line.supplier_id,
            supplier_name=quote.supplier_name,
            product_id=line.product_id,
            country=line.country,
            name=quote.name,
            sku=quote.sku,
            quantity=quantity,
            price=quote.price,
            currency=quote.currency,
        )
        session.add(item)
        existing[key] = item


async def draft_facts(session: AsyncSession, draft: OrderDraft) -> DraftFacts:
    """The draft with its lines in the order they were added."""
    items = await session.scalars(
        select(OrderDraftItem)
        .where(OrderDraftItem.draft_id == draft.id)
        .order_by(OrderDraftItem.created_at, OrderDraftItem.id)
    )
    return DraftFacts(
        id=draft.id,
        status=draft.status,
        delivery=draft.delivery,
        payment=draft.payment,
        comment=draft.comment,
        items=tuple(
            DraftItemFacts(
                id=item.id,
                supplier_id=item.supplier_org_id,
                supplier_name=item.supplier_name,
                product_id=item.product_id,
                name=item.name,
                sku=item.sku,
                quantity=item.quantity,
                price=item.price,
                currency=item.currency,
                country=item.country,
            )
            for item in items
        ),
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )
