"""Sending a draft: re-quote, reserve, split by supplier, create orders (G2.3).

The whole send is one transaction. The stock it holds, the orders that hold it and the
draft's new status commit together or not at all, so a process that dies midway leaves
nothing behind: no stock held for an order that does not exist, no draft that cannot be
sent again. Suppliers and their listings are locked in the order of their ids; two stores
that send to the same suppliers wait for each other instead of deadlocking.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK, MarketQuote
from gorbusha.features.orders.application.draft_lines import LineKey
from gorbusha.features.orders.application.facts import OrderFacts, live_orders, order_facts
from gorbusha.features.orders.application.held_stock import units_of
from gorbusha.features.orders.application.sent_orders import OrderOrigin, SendContext, write_order
from gorbusha.features.orders.domain.orders import DraftStatus
from gorbusha.features.orders.infrastructure.records import Order, OrderDraft, OrderDraftItem
from gorbusha.features.workspaces.contracts import ACCOUNT_READER

type SupplierItems = Mapping[UUID, Sequence[OrderDraftItem]]
type Quotes = Mapping[LineKey, MarketQuote]


class DraftSender:
    """Turns one open draft into one order per supplier."""

    def __init__(
        self, transactions: Transactions, ports: PortDirectory, outbox: EventOutbox
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._outbox = outbox

    async def send(
        self,
        org_id: UUID,
        user_id: UUID,
        draft_id: UUID,
        origin: OrderOrigin | None = None,
    ) -> tuple[OrderFacts, ...]:
        """Send once; a repeated send returns the orders the first one created."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            # Блокировка черновика ставит повторную отправку в очередь: она дождётся фиксации
            # первой и вернёт её заказы.
            draft = await session.get(OrderDraft, draft_id, with_for_update=True)
            if draft is None or draft.org_id != org_id:
                raise AppError("draft_not_found", HTTPStatus.NOT_FOUND)
            if draft.status == DraftStatus.SPLIT:
                return await self._existing(session, org_id, draft_id)
            groups = await _by_supplier(session, draft_id)
            if not groups:
                raise AppError("draft_empty", HTTPStatus.UNPROCESSABLE_ENTITY)
            quotes = await self._quotes(session, groups)
            await self._reserve(session, groups)
            context = SendContext(
                draft,
                user_id,
                quotes,
                await self._ports.get(ACCOUNT_READER).account(session, org_id),
                origin or OrderOrigin(),
                datetime.now(UTC),
            )
            return await self._create(session, context, groups)

    async def _quotes(self, session: AsyncSession, groups: SupplierItems) -> Quotes:
        """The locked listings of every line; a missing or repriced one refuses the send."""
        market = self._ports.get(MARKET_STOCK)
        found: dict[LineKey, MarketQuote] = {}
        for supplier_id, items in groups.items():
            products = tuple({item.product_id for item in items})
            quotes = await market.quotes(supplier_id, products, session=session)
            for item in items:
                listing = quotes.get(item.product_id)
                quote = None if listing is None else listing.from_country(item.country)
                if quote is None:
                    raise _refused("listing_not_found", item)
                if quote.price != item.price:
                    raise _refused("price_changed", item)
                found[(supplier_id, item.product_id, item.country)] = quote
        return found

    async def _reserve(self, session: AsyncSession, groups: SupplierItems) -> None:
        market = self._ports.get(MARKET_STOCK)
        for supplier_id, items in groups.items():
            lines, countries = units_of(items)
            await market.reserve(supplier_id, lines, countries=countries, session=session)

    async def _create(
        self, session: AsyncSession, context: SendContext, groups: SupplierItems
    ) -> tuple[OrderFacts, ...]:
        facts: list[OrderFacts] = []
        for supplier_id, items in groups.items():
            order = await write_order(session, self._outbox, context, supplier_id, items)
            facts.append(await order_facts(session, order))
        context.draft.status = DraftStatus.SPLIT
        context.draft.updated_at = context.now
        return await live_orders(session, facts, self._ports)

    async def _existing(
        self, session: AsyncSession, org_id: UUID, draft_id: UUID
    ) -> tuple[OrderFacts, ...]:
        orders = await session.scalars(
            select(Order)
            .where(Order.org_id == org_id, Order.draft_id == draft_id)
            .order_by(Order.created_at, Order.id)
        )
        found = [await order_facts(session, order) for order in list(orders)]
        return await live_orders(session, found, self._ports)


async def _by_supplier(session: AsyncSession, draft_id: UUID) -> SupplierItems:
    """The draft's lines by supplier; the suppliers in the order their listings are locked."""
    items = await session.scalars(
        select(OrderDraftItem)
        .where(OrderDraftItem.draft_id == draft_id)
        .order_by(OrderDraftItem.supplier_org_id, OrderDraftItem.created_at, OrderDraftItem.id)
    )
    groups: dict[UUID, list[OrderDraftItem]] = {}
    for item in items:
        groups.setdefault(item.supplier_org_id, []).append(item)
    return groups


def _refused(code: str, item: OrderDraftItem) -> AppError:
    return AppError(code, HTTPStatus.CONFLICT, params={"product_id": str(item.product_id)})
