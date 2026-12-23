"""The open API's sale rows (G5.2)."""

import base64
import binascii
from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import InvalidCursorError
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.contracts.open import OpenSale, OpenSalePage
from gorbusha.features.sales.domain.sales import SaleDraft
from gorbusha.features.sales.infrastructure.records import Sale

MAX_LIMIT = 200


class OpenSaleService:
    """Reads a store's sales by its external cursor."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox | None = None) -> None:
        self._transactions = transactions
        self._outbox = outbox

    async def list(
        self,
        org_id: UUID,
        *,
        since: datetime | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> OpenSalePage:
        size = max(1, min(limit, MAX_LIMIT))
        conditions = [Sale.org_id == org_id]
        if since is not None:
            conditions.append(Sale.occurred_at >= since)
        after = _cursor(cursor)
        if after is not None:
            at, sale_id = after
            conditions.append(
                sa.or_(
                    Sale.occurred_at < at,
                    sa.and_(Sale.occurred_at == at, Sale.id < sale_id),
                )
            )
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = list(
                await session.scalars(
                    sa.select(Sale)
                    .where(*conditions)
                    .order_by(Sale.occurred_at.desc(), Sale.id.desc())
                    .limit(size + 1)
                )
            )
        extra = len(rows) > size
        rows = rows[:size]
        items = tuple(
            OpenSale(
                row.id,
                row.number,
                row.org_id,
                row.channel,
                row.status,
                row.total,
                row.occurred_at,
            )
            for row in rows
        )
        return OpenSalePage(items, _encode(rows[-1]) if extra and rows else None)

    async def get(self, session: AsyncSession, org_id: UUID, sale_id: UUID) -> OpenSale | None:
        row = await session.scalar(sa.select(Sale).where(Sale.id == sale_id, Sale.org_id == org_id))
        return None if row is None else _sale(row)

    async def record(
        self,
        org_id: UUID,
        draft: SaleDraft,
        idempotency_key: str,
        *,
        session: AsyncSession | None = None,
    ) -> OpenSale:
        """Record the sale through the same service as the cabinet's ingestion."""
        if self._outbox is None:
            raise NotImplementedError
        ingest = SalesIngest(self._transactions, self._outbox)
        if session is None:
            result = await ingest.record(org_id, draft, idempotency_key)
        else:
            result = await ingest.record_in(session, org_id, draft, idempotency_key)
        sale = result.sale
        return OpenSale(
            sale.id,
            sale.number,
            org_id,
            sale.channel,
            sale.status,
            sale.total,
            sale.occurred_at,
        )


def _sale(row: Sale) -> OpenSale:
    return OpenSale(
        row.id, row.number, row.org_id, row.channel, row.status, row.total, row.occurred_at
    )


def _encode(row: Sale) -> str:
    raw = f"{row.occurred_at.isoformat()}|{row.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _cursor(value: str | None) -> tuple[datetime, UUID] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        at, sale_id = raw.split("|", 1)
        return datetime.fromisoformat(at), UUID(sale_id)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise InvalidCursorError from error
