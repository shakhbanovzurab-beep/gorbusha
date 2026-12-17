"""Sending a draft: re-quote, reserve, split by supplier, create orders (G2.3)."""

from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK, MarketQuote, MarketStock
from gorbusha.features.orders.application.facts import OrderFacts, live_orders, order_facts
from gorbusha.features.orders.application.numbers import next_order_number
from gorbusha.features.orders.contracts.events import OrderCreated
from gorbusha.features.orders.domain.orders import (
    ActorSide,
    DraftStatus,
    OrderSource,
    OrderStatus,
    ReservationState,
)
from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderDraft,
    OrderDraftItem,
    OrderEvent,
    OrderItem,
    OrderReservation,
)
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountFacts

EXPECTED_DAYS = 3


@dataclass(frozen=True, slots=True)
class _OrderContext:
    """The draft and store data one order line group is built from."""

    org_id: UUID
    user_id: UUID
    plan: SendPlan
    draft: OrderDraft
    now: datetime
    store_name: str
    source: OrderSource


@dataclass(frozen=True, slots=True)
class OrderOrigin:
    """Where an order comes from and, for an external caller, its idempotency facts."""

    source: OrderSource = OrderSource.CABINET
    idempotency_key: str | None = None
    idempotency_hash: str | None = None


@dataclass(frozen=True, slots=True)
class SendPlan:
    """The draft as it was claimed, with its quoted listings and store profile."""

    draft_id: UUID
    groups: Mapping[UUID, dict[UUID, int]]
    quotes: Mapping[tuple[UUID, UUID], MarketQuote]
    store: AccountFacts | None
    source: OrderSource
    idempotency_key: str | None = None
    idempotency_hash: str | None = None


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
        origin = origin or OrderOrigin()
        snapshot = await self._claim(org_id, user_id, draft_id)
        if snapshot is None:
            return await self._existing(org_id, draft_id)
        items, store = snapshot
        groups = _groups(items)
        market = self._ports.get(MARKET_STOCK)
        reserved: list[tuple[UUID, dict[UUID, int]]] = []
        try:
            quotes = await self._quotes(market, items)
            for supplier_id, lines in groups.items():
                await market.reserve(supplier_id, lines)
                reserved.append((supplier_id, lines))
            return await self._create(
                org_id,
                user_id,
                SendPlan(
                    draft_id,
                    groups,
                    quotes,
                    store,
                    origin.source,
                    origin.idempotency_key,
                    origin.idempotency_hash,
                ),
            )
        except Exception:
            for supplier_id, lines in reversed(reserved):
                with suppress(Exception):
                    await market.release(supplier_id, lines)
            await self._reopen(org_id, draft_id)
            raise

    async def _claim(
        self, org_id: UUID, user_id: UUID, draft_id: UUID
    ) -> tuple[tuple[OrderDraftItem, ...], AccountFacts | None] | None:
        """Mark the draft sending and snapshot its lines; split returns None."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            draft = await session.get(OrderDraft, draft_id, with_for_update=True)
            if draft is None or draft.org_id != org_id:
                raise AppError("draft_not_found", HTTPStatus.NOT_FOUND)
            if draft.status == DraftStatus.SPLIT:
                return None
            if draft.status == DraftStatus.SENDING:
                raise AppError("draft_being_sent", HTTPStatus.CONFLICT)
            items = tuple(
                await session.scalars(
                    select(OrderDraftItem)
                    .where(OrderDraftItem.draft_id == draft.id)
                    .order_by(OrderDraftItem.created_at, OrderDraftItem.id)
                )
            )
            if not items:
                raise AppError("draft_empty", HTTPStatus.UNPROCESSABLE_ENTITY)
            draft.status = DraftStatus.SENDING
            draft.updated_at = datetime.now(UTC)
            store = await self._ports.get(ACCOUNT_READER).account(session, org_id)
        return items, store

    async def _quotes(
        self, market: MarketStock, items: tuple[OrderDraftItem, ...]
    ) -> Mapping[tuple[UUID, UUID], MarketQuote]:
        by_supplier: dict[UUID, set[UUID]] = {}
        for item in items:
            by_supplier.setdefault(item.supplier_org_id, set()).add(item.product_id)
        found: dict[tuple[UUID, UUID], MarketQuote] = {}
        for supplier_id, product_ids in by_supplier.items():
            supplier_quotes = await market.quotes(supplier_id, tuple(product_ids))
            for product_id, quote in supplier_quotes.items():
                found[(supplier_id, product_id)] = quote
        for item in items:
            found_quote = found.get((item.supplier_org_id, item.product_id))
            if found_quote is None:
                raise AppError(
                    "listing_not_found",
                    HTTPStatus.CONFLICT,
                    params={"product_id": str(item.product_id)},
                )
            if found_quote.price != item.price:
                raise AppError(
                    "price_changed",
                    HTTPStatus.CONFLICT,
                    params={"product_id": str(item.product_id)},
                )
        return found

    async def _create(self, org_id: UUID, user_id: UUID, plan: SendPlan) -> tuple[OrderFacts, ...]:
        now = datetime.now(UTC)
        store = plan.store
        store_name = "" if store is None else store.name or "Store"
        facts: list[OrderFacts] = []
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            draft = await session.get(OrderDraft, plan.draft_id, with_for_update=True)
            if draft is None or draft.status != DraftStatus.SENDING:
                raise AppError("draft_being_sent", HTTPStatus.CONFLICT)
            context = _OrderContext(org_id, user_id, plan, draft, now, store_name, plan.source)
            for supplier_id, supplier_items in (
                await self._by_supplier(session, plan.draft_id)
            ).items():
                order = await self._order(session, context, supplier_id, supplier_items)
                facts.append(await order_facts(session, order))
            draft.status = DraftStatus.SPLIT
            draft.updated_at = now
            return await live_orders(session, facts, self._ports)

    @staticmethod
    async def _by_supplier(
        session: AsyncSession, draft_id: UUID
    ) -> dict[UUID, list[OrderDraftItem]]:
        items = list(
            await session.scalars(select(OrderDraftItem).where(OrderDraftItem.draft_id == draft_id))
        )
        groups: dict[UUID, list[OrderDraftItem]] = {}
        for item in items:
            groups.setdefault(item.supplier_org_id, []).append(item)
        return groups

    async def _order(
        self,
        session: AsyncSession,
        context: _OrderContext,
        supplier_id: UUID,
        items: list[OrderDraftItem],
    ) -> Order:
        plan, draft, store = context.plan, context.draft, context.plan.store
        quote = plan.quotes[(supplier_id, items[0].product_id)]
        order = Order(
            id=new_id(),
            number=await next_order_number(session),
            draft_id=plan.draft_id,
            org_id=context.org_id,
            supplier_org_id=supplier_id,
            store_name=context.store_name,
            store_city="" if store is None else store.city,
            store_contact="" if store is None else store.contact_name,
            store_phone="" if store is None else store.phone,
            store_profile="" if store is None or store.store is None else store.store.profile,
            store_address="" if store is None else store.address,
            store_telegram=""
            if store is None or store.store is None
            else store.store.telegram_username,
            supplier_name=items[0].supplier_name or quote.supplier_name,
            supplier_city=quote.supplier_city,
            supplier_contact=quote.supplier_contact,
            supplier_phone=quote.supplier_phone,
            status=OrderStatus.SENT,
            source=context.source,
            api_idempotency_key=plan.idempotency_key,
            api_idempotency_hash=plan.idempotency_hash,
            payment=draft.payment,
            delivery=draft.delivery,
            comment=draft.comment,
            expected_at=context.now + timedelta(days=EXPECTED_DAYS),
            created_at=context.now,
            updated_at=context.now,
        )
        session.add(order)
        await session.flush()
        await self._lines(session, context, order, supplier_id, items)
        session.add(
            OrderEvent(
                id=new_id(),
                order_id=order.id,
                org_id=context.org_id,
                supplier_org_id=supplier_id,
                from_status=None,
                to_status=OrderStatus.SENT,
                actor_user_id=context.user_id,
                actor_side=ActorSide.STORE,
                note="draft sent",
                created_at=context.now,
            )
        )
        await self._outbox.add(
            session,
            OrderCreated(
                order_id=order.id,
                store_org_id=context.org_id,
                supplier_org_id=supplier_id,
                status=OrderStatus.SENT.value,
                created_at=context.now,
            ),
        )
        return order

    @staticmethod
    async def _lines(
        session: AsyncSession,
        context: _OrderContext,
        order: Order,
        supplier_id: UUID,
        items: list[OrderDraftItem],
    ) -> None:
        for item in items:
            session.add(
                OrderItem(
                    id=new_id(),
                    order_id=order.id,
                    org_id=context.org_id,
                    supplier_org_id=supplier_id,
                    product_id=item.product_id,
                    name=item.name,
                    sku=item.sku,
                    quantity=item.quantity,
                    price=item.price,
                    cost=context.plan.quotes[(supplier_id, item.product_id)].purchase_price,
                    currency=item.currency,
                    created_at=context.now,
                )
            )
            session.add(
                OrderReservation(
                    id=new_id(),
                    order_id=order.id,
                    org_id=context.org_id,
                    supplier_org_id=supplier_id,
                    product_id=item.product_id,
                    quantity=item.quantity,
                    state=ReservationState.HELD,
                    created_at=context.now,
                    updated_at=context.now,
                )
            )

    async def _existing(self, org_id: UUID, draft_id: UUID) -> tuple[OrderFacts, ...]:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            orders = list(
                await session.scalars(
                    select(Order)
                    .where(Order.org_id == org_id, Order.draft_id == draft_id)
                    .order_by(Order.created_at, Order.id)
                )
            )
            found = [await order_facts(session, order) for order in orders]
            return await live_orders(session, found, self._ports)

    async def _reopen(self, org_id: UUID, draft_id: UUID) -> None:
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await session.get(OrderDraft, draft_id, with_for_update=True)
            if draft is not None and draft.status == DraftStatus.SENDING:
                draft.status = DraftStatus.OPEN
                draft.updated_at = datetime.now(UTC)


def _groups(items: tuple[OrderDraftItem, ...]) -> dict[UUID, dict[UUID, int]]:
    groups: dict[UUID, dict[UUID, int]] = {}
    for item in items:
        groups.setdefault(item.supplier_org_id, {})[item.product_id] = item.quantity
    return groups
