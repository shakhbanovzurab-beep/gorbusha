"""The store's editable multi-supplier draft (G2.2)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK, MarketQuote
from gorbusha.features.orders.domain.orders import (
    DeliveryKind,
    DraftStatus,
    PaymentStatus,
    clamps_quantity,
)
from gorbusha.features.orders.infrastructure.records import OrderDraft, OrderDraftItem


@dataclass(frozen=True, slots=True)
class DraftItemFacts:
    """One line of a draft, with the supplier name the store can read without RLS."""

    id: UUID
    supplier_id: UUID
    supplier_name: str
    product_id: UUID
    name: str
    sku: str | None
    quantity: int
    price: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class DraftFacts:
    """A draft and its lines."""

    id: UUID
    status: str
    delivery: str
    payment: str
    comment: str
    items: tuple[DraftItemFacts, ...]
    created_at: datetime
    updated_at: datetime

    @property
    def total(self) -> Decimal:
        return sum((item.price * item.quantity for item in self.items), Decimal("0"))

    @property
    def units(self) -> int:
        return sum(item.quantity for item in self.items)

    @property
    def supplier_count(self) -> int:
        return len({item.supplier_id for item in self.items})


@dataclass(frozen=True, slots=True)
class DraftPatch:
    """The fields of a draft to change."""

    delivery: str | None = None
    payment: str | None = None
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class AddLine:
    """What the store sends when adding a market product to its draft."""

    supplier_id: UUID
    product_id: UUID
    quantity: int


class Drafts:
    """Creates, edits, reads and deletes a store's draft."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def list(self, home: Home, org_id: UUID) -> tuple[DraftFacts, ...]:
        """The store's open draft, or none after it was sent."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            drafts = list(
                await session.scalars(
                    select(OrderDraft)
                    .where(OrderDraft.org_id == org_id, OrderDraft.status == DraftStatus.OPEN)
                    .order_by(OrderDraft.created_at)
                )
            )
            return tuple([await self._facts(session, draft) for draft in drafts])

    async def get(self, home: Home, org_id: UUID, draft_id: UUID) -> DraftFacts:
        """One draft of this store; another store's draft is not found."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            return await self._facts(session, await self._draft(session, org_id, draft_id))

    async def create(self, home: Home, org_id: UUID, user_id: UUID) -> DraftFacts:
        """The open draft, creating it once."""
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
            found = await session.scalar(
                select(OrderDraft).where(
                    OrderDraft.org_id == org_id, OrderDraft.status == DraftStatus.OPEN
                )
            )
            if found is None:
                found = OrderDraft(id=new_id(), org_id=org_id, user_id=user_id)
                session.add(found)
                await session.flush()
            return await self._facts(session, found)

    async def patch(
        self, home: Home, org_id: UUID, draft_id: UUID, patch: DraftPatch
    ) -> DraftFacts:
        """Change the draft's delivery, payment or comment."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            if patch.delivery is not None:
                if patch.delivery not in {item.value for item in DeliveryKind}:
                    raise AppError("delivery_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
                draft.delivery = patch.delivery
            if patch.payment is not None:
                if patch.payment not in {item.value for item in PaymentStatus}:
                    raise AppError("payment_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
                draft.payment = patch.payment
            if patch.comment is not None:
                draft.comment = patch.comment.strip()[:2000]
            draft.updated_at = datetime.now(UTC)
            return await self._facts(session, draft)

    async def add_items(
        self, home: Home, org_id: UUID, draft_id: UUID, lines: Sequence[AddLine]
    ) -> DraftFacts:
        """Add market products, merging the same supplier and product."""
        if not lines:
            raise AppError("draft_items_empty", HTTPStatus.UNPROCESSABLE_ENTITY)
        quotes = await self._quotes(home, lines)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            existing = {
                (item.supplier_org_id, item.product_id): item
                for item in await session.scalars(
                    select(OrderDraftItem).where(OrderDraftItem.draft_id == draft_id)
                )
            }
            for line in lines:
                quote = quotes.get((line.supplier_id, line.product_id))
                if quote is None:
                    raise AppError(
                        "listing_not_found", HTTPStatus.NOT_FOUND,
                        params={"product_id": str(line.product_id)},
                    )  # fmt: skip
                item = existing.get((line.supplier_id, line.product_id))
                quantity = clamps_quantity(line.quantity)
                if item is None:
                    item = OrderDraftItem(
                        id=new_id(),
                        org_id=org_id,
                        draft_id=draft_id,
                        supplier_org_id=line.supplier_id,
                        supplier_name=quote.supplier_name,
                        product_id=line.product_id,
                        name=quote.name,
                        sku=quote.sku,
                        quantity=quantity,
                        price=quote.price,
                        currency=quote.currency,
                    )
                    session.add(item)
                    existing[(line.supplier_id, line.product_id)] = item
                else:
                    item.quantity = clamps_quantity(item.quantity + quantity)
                    item.price = quote.price
                    item.name = quote.name
                    item.sku = quote.sku
                    item.updated_at = datetime.now(UTC)
            draft.updated_at = datetime.now(UTC)
            await session.flush()
            return await self._facts(session, draft)

    async def set_quantity(
        self, home: Home, org_id: UUID, draft_id: UUID, item_id: UUID, quantity: int
    ) -> DraftFacts:
        """Change one line's quantity."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            item = await session.get(OrderDraftItem, item_id, with_for_update=True)
            if item is None or item.draft_id != draft_id:
                raise AppError("draft_item_not_found", HTTPStatus.NOT_FOUND)
            item.quantity = clamps_quantity(quantity)
            item.updated_at = datetime.now(UTC)
            draft.updated_at = datetime.now(UTC)
            return await self._facts(session, draft)

    async def remove_item(
        self, home: Home, org_id: UUID, draft_id: UUID, item_id: UUID
    ) -> DraftFacts:
        """Remove one line."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            removed = await session.scalar(
                delete(OrderDraftItem)
                .where(OrderDraftItem.id == item_id, OrderDraftItem.draft_id == draft_id)
                .returning(OrderDraftItem.id)
            )
            if removed is None:
                raise AppError("draft_item_not_found", HTTPStatus.NOT_FOUND)
            draft.updated_at = datetime.now(UTC)
            return await self._facts(session, draft)

    async def delete(self, home: Home, org_id: UUID, draft_id: UUID) -> None:
        """Delete the open draft and its lines."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            await session.delete(draft)

    async def discard_open(self, home: Home, org_id: UUID, draft_id: UUID) -> None:
        """Remove a draft only while nobody is sending it; a split or sending one stays."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            draft = await session.get(OrderDraft, draft_id, with_for_update=True)
            if draft is not None and draft.org_id == org_id and draft.status == DraftStatus.OPEN:
                await session.delete(draft)

    async def _quotes(
        self, home: Home, lines: Sequence[AddLine]
    ) -> Mapping[tuple[UUID, UUID], MarketQuote]:
        market = self._ports.get(MARKET_STOCK)
        products: dict[UUID, set[UUID]] = {}
        for line in lines:
            products.setdefault(line.supplier_id, set()).add(line.product_id)
        found: dict[tuple[UUID, UUID], MarketQuote] = {}
        for supplier_id, product_ids in products.items():
            for product_id, quote in (
                await market.quotes(home, supplier_id, tuple(product_ids))
            ).items():
                found[(supplier_id, product_id)] = quote
        return found

    @staticmethod
    async def _draft(
        session: AsyncSession, org_id: UUID, draft_id: UUID, *, lock: bool = False
    ) -> OrderDraft:
        statement = select(OrderDraft).where(OrderDraft.id == draft_id, OrderDraft.org_id == org_id)
        if lock:
            statement = statement.with_for_update()
        draft = await session.scalar(statement)
        if draft is None:
            raise AppError("draft_not_found", HTTPStatus.NOT_FOUND)
        return draft

    @staticmethod
    async def _facts(session: AsyncSession, draft: OrderDraft) -> DraftFacts:
        items = list(
            await session.scalars(
                select(OrderDraftItem)
                .where(OrderDraftItem.draft_id == draft.id)
                .order_by(OrderDraftItem.created_at, OrderDraftItem.id)
            )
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
                )
                for item in items
            ),
            created_at=draft.created_at,
            updated_at=draft.updated_at,
        )
