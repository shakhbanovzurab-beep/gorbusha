"""The inv-1 check: directory entries whose account is missing (§16.4).

Every hour, after the claim sweep has settled the claims older than 10 minutes: each entry
not freed by an erasure and unchanged for 10 minutes must lead to an account. The count
becomes the monitor's gauge `gorbusha_identity_directory_orphans`, zero while every address
leads to an account. An orphan comes only from a fault, and an hour is soon enough to page.
A database out of reach keeps the gauge as it was and says so in the log, since an unread
directory must not read as a clean one.
"""

from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import structlog
from prometheus_client import CollectorRegistry, Gauge
from sqlalchemy import select

from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.domain.registration import DirectoryState
from gorbusha.features.identity.infrastructure.records import DirectoryEntry, User

ORPHAN_AGE: Final = timedelta(minutes=10)
# В строку журнала попадают первые id: их хватает, чтобы начать разбор.
LOGGED_IDS: Final = 20
log = structlog.stdlib.get_logger(__name__)


class DirectoryCheck:
    """Counts the directory's entries without an account and sets the monitor's gauge."""

    def __init__(self, transactions: Transactions, registry: CollectorRegistry) -> None:
        self._transactions = transactions
        self._orphans = Gauge(
            "gorbusha_identity_directory_orphans",
            "Записи каталога старше 10 минут без аккаунта",
            registry=registry,
        )

    async def run(self, now: datetime | None = None) -> int | None:
        """The orphans; None when the database could not be read."""
        cutoff = (now or datetime.now(UTC)) - ORPHAN_AGE
        query = (
            select(DirectoryEntry.user_id)
            .outerjoin(User, User.id == DirectoryEntry.user_id)
            .where(
                DirectoryEntry.state != DirectoryState.DELETED.value,
                DirectoryEntry.updated_at < cutoff,
                User.id.is_(None),
            )
            .order_by(DirectoryEntry.user_id)
        )
        try:
            async with self._transactions.begin(TenancyScope(), read_only=True) as session:
                orphans: list[UUID] = list(await session.scalars(query))
        except DatabaseUnavailableError:
            log.warning("Проверка каталога пропущена: база недоступна")
            return None
        self._orphans.set(len(orphans))
        if orphans:
            log.error(
                "В каталоге есть адреса без аккаунта",
                count=len(orphans),
                user_ids=[str(user_id) for user_id in orphans[:LOGGED_IDS]],
            )
        return len(orphans)
