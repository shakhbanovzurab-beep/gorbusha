"""Idempotent sale ingestion from an external channel (G3.3)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.sales.application.reads import SaleFacts, sale_facts
from gorbusha.features.sales.contracts.events import SaleRecorded
from gorbusha.features.sales.domain.sales import (
    SaleChannel,
    SaleDraft,
    cost_of,
    margin_of,
    request_hash,
    total_of,
)
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem

# Позиций в одной продаже: заявка бота из файла Excel бывает длиннее сотни строк, которой
# ограничен запрос внешнего API (его предел держит схема запроса).
MAX_LINES = 1000


@dataclass(frozen=True, slots=True)
class IngestResult:
    """The sale and whether this request created or updated it."""

    sale: SaleFacts
    created: bool


class SalesIngest:
    """Records a sale and makes a repeat of the same request harmless."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox) -> None:
        self._transactions = transactions
        self._outbox = outbox

    async def record(self, org_id: UUID, draft: SaleDraft, idempotency_key: str) -> IngestResult:
        """Insert the sale, or return/update the one the key or external id already names."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            return await self.record_in(session, org_id, draft, idempotency_key)

    async def record_in(
        self, session: AsyncSession, org_id: UUID, draft: SaleDraft, idempotency_key: str
    ) -> IngestResult:
        """`record` in the caller's transaction: the sale stands or falls with its cause.

        A refused draft raises before anything is written, so the caller may go on.
        """
        digest = request_hash(draft)
        _validate(draft)
        await _be_only_writer(session, org_id, draft.external_id, idempotency_key)
        keyed = await session.scalar(
            select(Sale).where(Sale.org_id == org_id, Sale.idempotency_key == idempotency_key)
        )
        if keyed is not None:
            if keyed.request_hash != digest:
                raise AppError("idempotency_conflict", HTTPStatus.UNPROCESSABLE_ENTITY)
            return IngestResult(await sale_facts(session, keyed), created=False)
        existing = await session.scalar(
            select(Sale)
            .where(Sale.org_id == org_id, Sale.external_id == draft.external_id)
            .with_for_update()
        )
        if existing is not None:
            await self._update(session, existing, draft, digest, idempotency_key)
            return IngestResult(await sale_facts(session, existing), created=False)
        sale = await self._create(session, org_id, draft, digest, idempotency_key)
        return IngestResult(await sale_facts(session, sale), created=True)

    async def _create(
        self,
        session: AsyncSession,
        org_id: UUID,
        draft: SaleDraft,
        digest: str,
        idempotency_key: str,
    ) -> Sale:
        number = int(await session.scalar(text("SELECT nextval('sales_number_seq')")))
        at = draft.occurred_at or datetime.now(UTC)
        sale = Sale(
            id=new_id(),
            org_id=org_id,
            number=f"ПР-{number:05d}",
            external_id=draft.external_id,
            idempotency_key=idempotency_key,
            request_hash=digest,
            channel=draft.channel.value,
            status=draft.status.value,
            customer=draft.customer.strip(),
            customer_phone=_optional(draft.customer_phone),
            customer_username=_optional(draft.customer_username),
            customer_address=_optional(draft.customer_address),
            bot_username=draft.bot_username,
            manager=draft.manager,
            total=total_of(draft.lines),
            cost=cost_of(draft.lines),
            margin=margin_of(draft.lines),
            occurred_at=at,
            created_at=at,
            updated_at=at,
        )
        session.add(sale)
        await session.flush()
        await self._lines(session, sale, draft)
        await self._event(session, sale)
        return sale

    async def _update(
        self,
        session: AsyncSession,
        sale: Sale,
        draft: SaleDraft,
        digest: str,
        idempotency_key: str,
    ) -> None:
        at = draft.occurred_at or datetime.now(UTC)
        sale.idempotency_key = idempotency_key
        sale.request_hash = digest
        sale.channel = draft.channel.value
        sale.status = draft.status.value
        sale.status_reason = None
        sale.customer = draft.customer.strip()
        sale.customer_phone = _optional(draft.customer_phone)
        sale.customer_username = _optional(draft.customer_username)
        sale.customer_address = _optional(draft.customer_address)
        sale.bot_username = draft.bot_username
        sale.manager = draft.manager
        sale.total = total_of(draft.lines)
        sale.cost = cost_of(draft.lines)
        sale.margin = margin_of(draft.lines)
        sale.occurred_at = at
        sale.updated_at = datetime.now(UTC)
        await session.execute(delete(SaleItem).where(SaleItem.sale_id == sale.id))
        await self._lines(session, sale, draft)
        await self._event(session, sale)

    async def _lines(self, session: AsyncSession, sale: Sale, draft: SaleDraft) -> None:
        for line in draft.lines:
            session.add(
                SaleItem(
                    id=new_id(),
                    sale_id=sale.id,
                    org_id=sale.org_id,
                    sku=line.sku.strip(),
                    name=line.name.strip(),
                    quantity=line.quantity,
                    price=line.price,
                    cost=line.cost,
                    created_at=sale.occurred_at,
                )
            )

    async def _event(self, session: AsyncSession, sale: Sale) -> None:
        await self._outbox.add(
            session,
            SaleRecorded(
                sale_id=sale.id,
                store_org_id=sale.org_id,
                channel=sale.channel,
                status=sale.status,
                total=sale.total,
                occurred_at=sale.occurred_at,
            ),
        )


async def _be_only_writer(session: AsyncSession, org_id: UUID, *names: str) -> None:
    """Make parallel repeats of one sale wait for each other instead of colliding.

    Without it two repeats both miss the sale and the slower one breaks the unique index: the
    caller got a 500 where the contract promises the same sale. Names are taken in one order.
    """
    for name in sorted(set(names)):
        await session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(f"sale:{org_id}:{name}", 0)))
        )


def _validate(draft: SaleDraft) -> None:
    if not 1 <= len(draft.external_id.strip()) <= 120:
        raise AppError("sale_external_id_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if not draft.lines or len(draft.lines) > MAX_LINES:
        raise AppError("sale_items_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    for line in draft.lines:
        if not 1 <= line.quantity <= 9999:
            raise AppError("sale_quantity_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if line.price < 0 or line.cost < 0:
            raise AppError("sale_price_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if not 1 <= len(line.name.strip()) <= 300:
            raise AppError("sale_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if len(draft.customer) > 200:
        raise AppError("sale_customer_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    _validate_contacts(draft)
    if draft.channel is SaleChannel.TELEGRAM and not draft.bot_username:
        raise AppError("sale_bot_missing", HTTPStatus.UNPROCESSABLE_ENTITY)


def _validate_contacts(draft: SaleDraft) -> None:
    for value, limit, code in (
        (draft.customer_phone, 32, "sale_customer_phone_invalid"),
        (draft.customer_username, 64, "sale_customer_username_invalid"),
        (draft.customer_address, 500, "sale_customer_address_invalid"),
    ):
        if value and len(value.strip()) > limit:
            raise AppError(code, HTTPStatus.UNPROCESSABLE_ENTITY)


def _optional(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None
