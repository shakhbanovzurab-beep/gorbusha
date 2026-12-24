"""Changing a sale's status and lines and deleting a mistaken sale (2026-12-08)."""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.application.composition import Composition, rewrite_lines
from gorbusha.features.sales.application.reads import SaleFacts, sale_facts
from gorbusha.features.sales.contracts.events import SaleDeleted, SaleRecorded
from gorbusha.features.sales.contracts.origin import SALE_ORIGINS
from gorbusha.features.sales.domain.sales import SaleStatus
from gorbusha.features.sales.infrastructure.records import Sale

MAX_REASON = 300


class SalesManage:
    """Writes one store's sale status and removes sales recorded by mistake."""

    def __init__(
        self, transactions: Transactions, outbox: EventOutbox, ports: PortDirectory
    ) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._ports = ports

    async def change_status(
        self,
        org_id: UUID,
        sale_id: UUID,
        status: SaleStatus,
        reason: str,
    ) -> SaleFacts:
        """Set the status; a refund keeps its reason, other statuses clear it."""
        note = _reason_of(status, reason)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            sale = await _sale_or_404(session, org_id, sale_id)
            sale.status = status.value
            sale.status_reason = note
            sale.updated_at = datetime.now(UTC)
            await self._outbox.add(
                session,
                SaleRecorded(
                    sale_id=sale.id,
                    store_org_id=org_id,
                    channel=sale.channel,
                    status=sale.status,
                    total=sale.total,
                    occurred_at=sale.occurred_at,
                ),
            )
            await session.flush()
            return await sale_facts(session, sale)

    async def edit_lines(self, org_id: UUID, sale_id: UUID, wanted: Composition) -> SaleFacts:
        """Change what a sale awaiting payment consists of, together with its origin's record."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            sale = await _sale_or_404(session, org_id, sale_id)
            if await rewrite_lines(session, self._ports, sale, wanted):
                await self._outbox.add(
                    session,
                    SaleRecorded(
                        sale_id=sale.id,
                        store_org_id=org_id,
                        channel=sale.channel,
                        status=sale.status,
                        total=sale.total,
                        occurred_at=sale.occurred_at,
                    ),
                )
            return await sale_facts(session, sale)

    async def change_status_many(
        self,
        org_id: UUID,
        sale_ids: tuple[UUID, ...],
        status: SaleStatus,
        reason: str,
    ) -> int:
        """Set the same status on every found selected sale; how many actually changed."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            changed, _ = await self.apply_status_many(session, org_id, sale_ids, status, reason)
            return changed

    async def apply_status_many(
        self,
        session: AsyncSession,
        org_id: UUID,
        sale_ids: tuple[UUID, ...],
        status: SaleStatus,
        reason: str,
    ) -> tuple[int, int]:
        """In the caller's transaction: set status on found sales; changed and unchanged counts."""
        note = _reason_of(status, reason)
        ids = tuple(dict.fromkeys(sale_ids))
        if not ids:
            return 0, 0
        now = datetime.now(UTC)
        sales = list(
            await session.scalars(
                select(Sale)
                .where(Sale.id.in_(ids), Sale.org_id == org_id)
                .order_by(Sale.id)
                .with_for_update()
            )
        )
        changed = 0
        for sale in sales:
            if sale.status == status.value and sale.status_reason == note:
                continue
            sale.status = status.value
            sale.status_reason = note
            sale.updated_at = now
            await self._outbox.add(
                session,
                SaleRecorded(
                    sale_id=sale.id,
                    store_org_id=org_id,
                    channel=sale.channel,
                    status=sale.status,
                    total=sale.total,
                    occurred_at=sale.occurred_at,
                ),
            )
            changed += 1
        await session.flush()
        return changed, len(sales) - changed

    async def delete(self, org_id: UUID, sale_id: UUID) -> None:
        """Delete the sale for good: its lines and the request it was written from go with it."""
        if await self.delete_many(org_id, (sale_id,)) == 0:
            raise AppError("sale_not_found", HTTPStatus.NOT_FOUND)

    async def delete_many(self, org_id: UUID, sale_ids: tuple[UUID, ...]) -> int:
        """Delete every found selected sale for good, with its lines and its origin's record.

        The origin deletes its record in this transaction: a later change of prices or of the
        record itself has nothing left to write the sale from.
        """
        ids = tuple(dict.fromkeys(sale_ids))
        if not ids:
            return 0
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            sales = list(
                await session.scalars(
                    select(Sale)
                    .where(Sale.id.in_(ids), Sale.org_id == org_id)
                    .order_by(Sale.id)
                    .with_for_update()
                )
            )
            for sale in sales:
                await self._delete_sale(session, org_id, sale)
            await session.flush()
            names = tuple(sale.external_id for sale in sales if sale.external_id)
            for origin in self._ports.all(SALE_ORIGINS):
                await origin.sales_deleted(session, org_id, names)
            return len(sales)

    async def _delete_sale(self, session: AsyncSession, org_id: UUID, sale: Sale) -> None:
        await self._outbox.add(
            session,
            SaleDeleted(
                sale_id=sale.id,
                store_org_id=org_id,
                channel=sale.channel,
                total=sale.total,
                occurred_at=sale.occurred_at,
            ),
        )
        await session.delete(sale)


async def _sale_or_404(session: AsyncSession, org_id: UUID, sale_id: UUID) -> Sale:
    sale = await session.scalar(
        select(Sale).where(Sale.id == sale_id, Sale.org_id == org_id).with_for_update()
    )
    if sale is None:
        raise AppError("sale_not_found", HTTPStatus.NOT_FOUND)
    return sale


def _reason_of(status: SaleStatus, reason: str) -> str | None:
    note = reason.strip()
    if len(note) > MAX_REASON:
        raise AppError("sale_reason_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if status is SaleStatus.REFUNDED:
        if not note:
            raise AppError("sale_reason_required", HTTPStatus.UNPROCESSABLE_ENTITY)
        return note
    return None
