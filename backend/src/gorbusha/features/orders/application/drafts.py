"""The store's editable multi-supplier draft (G2.2)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.orders.application.draft_facts import (
    AddLine,
    DraftFacts,
    DraftItemFacts,
    DraftPatch,
)
from gorbusha.features.orders.application.draft_lines import draft_facts, line_quotes, put_lines
from gorbusha.features.orders.domain.orders import (
    MAX_QUANTITY,
    DeliveryKind,
    DraftStatus,
    PaymentStatus,
    clamps_quantity,
)
from gorbusha.features.orders.infrastructure.records import OrderDraft, OrderDraftItem

__all__ = ["AddLine", "DraftFacts", "DraftItemFacts", "DraftPatch", "Drafts"]


class Drafts:
    """Creates, edits, reads and deletes a store's draft."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def list(self, org_id: UUID) -> tuple[DraftFacts, ...]:
        """The store's open draft, or none after it was sent."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            drafts = list(
                await session.scalars(
                    select(OrderDraft)
                    .where(OrderDraft.org_id == org_id, OrderDraft.status == DraftStatus.OPEN)
                    .order_by(OrderDraft.created_at)
                )
            )
            return tuple([await draft_facts(session, draft) for draft in drafts])

    async def get(self, org_id: UUID, draft_id: UUID) -> DraftFacts:
        """One draft of this store; another store's draft is not found."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            return await draft_facts(session, await self._draft(session, org_id, draft_id))

    async def create(self, org_id: UUID, user_id: UUID) -> DraftFacts:
        """The open draft, creating it once."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            is_open = OrderDraft.status == DraftStatus.OPEN
            opened = select(OrderDraft).where(OrderDraft.org_id == org_id, is_open)
            found = await session.scalar(opened)
            if found is None:
                # Две вкладки открывают черновик разом: вторая ждёт первую и берёт её черновик.
                await session.execute(
                    insert(OrderDraft)
                    .values(id=new_id(), org_id=org_id, user_id=user_id)
                    .on_conflict_do_nothing(
                        index_elements=["org_id"], index_where=text("status = 'open'")
                    )
                )
                found = await session.scalar(opened)
            if found is None:
                raise AppError("draft_in_progress", HTTPStatus.CONFLICT)
            return await draft_facts(session, found)

    async def patch(self, org_id: UUID, draft_id: UUID, patch: DraftPatch) -> DraftFacts:
        """Change the draft's delivery, payment or comment."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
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
            return await draft_facts(session, draft)

    async def add_items(self, org_id: UUID, draft_id: UUID, lines: Sequence[AddLine]) -> DraftFacts:
        """Add market products, merging the same supplier, product and country."""
        if not lines:
            raise AppError("draft_items_empty", HTTPStatus.UNPROCESSABLE_ENTITY)
        quotes = await line_quotes(self._ports.get(MARKET_STOCK), lines)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            await put_lines(session, draft, lines, quotes)
            draft.updated_at = datetime.now(UTC)
            await session.flush()
            return await draft_facts(session, draft)

    async def set_quantity(
        self, org_id: UUID, draft_id: UUID, item_id: UUID, quantity: int
    ) -> DraftFacts:
        """Change one line's quantity."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            item = await session.get(OrderDraftItem, item_id, with_for_update=True)
            if item is None or item.draft_id != draft_id:
                raise AppError("draft_item_not_found", HTTPStatus.NOT_FOUND)
            item.quantity = clamps_quantity(quantity)
            item.updated_at = datetime.now(UTC)
            draft.updated_at = datetime.now(UTC)
            return await draft_facts(session, draft)

    async def remove_item(self, org_id: UUID, draft_id: UUID, item_id: UUID) -> DraftFacts:
        """Remove one line."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            removed = await session.scalar(
                delete(OrderDraftItem)
                .where(OrderDraftItem.id == item_id, OrderDraftItem.draft_id == draft_id)
                .returning(OrderDraftItem.id)
            )
            if removed is None:
                raise AppError("draft_item_not_found", HTTPStatus.NOT_FOUND)
            draft.updated_at = datetime.now(UTC)
            return await draft_facts(session, draft)

    async def set_items_quantity(
        self,
        org_id: UUID,
        draft_id: UUID,
        item_ids: Sequence[UUID],
        quantity: int,
    ) -> DraftFacts:
        """Set one quantity on several lines; unknown ids are ignored."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            now = datetime.now(UTC)
            await session.execute(
                update(OrderDraftItem)
                .where(OrderDraftItem.draft_id == draft_id, OrderDraftItem.id.in_(item_ids))
                .values(quantity=clamps_quantity(quantity), updated_at=now)
            )
            draft.updated_at = now
            return await draft_facts(session, draft)

    async def adjust_items_quantity(
        self,
        org_id: UUID,
        draft_id: UUID,
        item_ids: Sequence[UUID],
        delta: int,
    ) -> DraftFacts:
        """Change several lines by the same delta, clamping each to the allowed range."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            now = datetime.now(UTC)
            await session.execute(
                update(OrderDraftItem)
                .where(OrderDraftItem.draft_id == draft_id, OrderDraftItem.id.in_(item_ids))
                .values(
                    quantity=func.greatest(
                        1, func.least(MAX_QUANTITY, OrderDraftItem.quantity + delta)
                    ),
                    updated_at=now,
                )
            )
            draft.updated_at = now
            return await draft_facts(session, draft)

    async def remove_items(
        self, org_id: UUID, draft_id: UUID, item_ids: Sequence[UUID]
    ) -> DraftFacts:
        """Remove several lines at once; ids that are already gone are ignored."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            await session.execute(
                delete(OrderDraftItem).where(
                    OrderDraftItem.draft_id == draft_id, OrderDraftItem.id.in_(item_ids)
                )
            )
            draft.updated_at = datetime.now(UTC)
            return await draft_facts(session, draft)

    async def delete(self, org_id: UUID, draft_id: UUID) -> None:
        """Delete the open draft and its lines."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await self._draft(session, org_id, draft_id, lock=True)
            await session.delete(draft)

    async def discard_open(self, org_id: UUID, draft_id: UUID) -> None:
        """Remove a draft only while nobody is sending it; a split or sending one stays."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            draft = await session.get(OrderDraft, draft_id, with_for_update=True)
            if draft is not None and draft.org_id == org_id and draft.status == DraftStatus.OPEN:
                await session.delete(draft)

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
