"""The recovery of price lists and exports whose task is lost.

A price list waits in `processing` for its task. The task can be lost: the process dies
between the commit and the queue, Valkey loses its last second, or the deliveries run out
while the database is away. Nothing would finish such a list, and refreshing or moving it is
refused as long as it is being processed. The sweep sends the parse again, and after the last
attempt marks the list failed, so the person can start it once more. An export is asked for by
a person who waits for it, so a stale one is only marked failed.

A repeated parse is safe: a list that is ready is not parsed again, and a run that was only
slow and ends after the sweep gave up still writes its result.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import func, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.application.exports import UNFINISHED, CatalogExports
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.tasks import (
    PARSE_PRICE_LIST,
    CatalogTaskSender,
    ParsePriceListPayload,
)
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport
from gorbusha.features.catalog.infrastructure.work_records import CatalogExport

BATCH: Final = 200
# Дольше всех повторов брокера и обычного разбора: задача, видимо, потеряна.
LOST_AFTER: Final = timedelta(minutes=10)
# Разбор держит воркер не дольше 30 минут: после этого ждать уже нечего.
GIVE_UP_AFTER: Final = timedelta(minutes=45)
EXPORT_LOST_AFTER: Final = timedelta(minutes=35)
log = structlog.stdlib.get_logger(__name__)


class CatalogJobRecovery:
    """Sends lost parses again and closes the jobs nobody will finish."""

    def __init__(
        self,
        transactions: Transactions,
        jobs: tuple[PriceListImporter, CatalogExports],
        tasks: CatalogTaskSender,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._importer, self._exports = jobs
        self._tasks = tasks
        self._clock = clock

    async def run(self) -> None:
        """One pass over every account."""
        now = self._clock()
        started = func.max(PriceListImport.started_at)
        lists = (
            select(PriceList.org_id, PriceList.id, PriceList.file_key, started)
            .join(PriceListImport, PriceListImport.price_list_id == PriceList.id)
            .where(PriceList.status == "processing")
            .group_by(PriceList.org_id, PriceList.id, PriceList.file_key)
            .having(started <= now - LOST_AFTER)
            .order_by(started)
            .limit(BATCH)
        )
        exports = (
            select(CatalogExport.org_id, CatalogExport.id)
            .where(
                CatalogExport.state.in_(UNFINISHED),
                CatalogExport.created_at <= now - EXPORT_LOST_AFTER,
            )
            .order_by(CatalogExport.created_at)
            .limit(BATCH)
        )
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            stalled = (await session.execute(lists)).all()
            stale = (await session.execute(exports)).all()
        for org_id, price_list_id, file_key, started_at in stalled:
            if started_at <= now - GIVE_UP_AFTER:
                await self._importer.abandon(org_id, price_list_id, file_key)
                log.warning("Импорт прайса не завершился", price_list_id=str(price_list_id))
            elif not await self._resend(org_id, price_list_id, file_key):
                break
        for org_id, export_id in stale:
            await self._exports.abandon(org_id, export_id)
            log.warning("Выгрузка каталога не завершилась", export_id=str(export_id))

    async def _resend(self, org_id: UUID, price_list_id: UUID, file_key: str) -> bool:
        payload = ParsePriceListPayload(
            org_id=org_id, price_list_id=price_list_id, file_key=file_key
        )
        try:
            await self._tasks.send(PARSE_PRICE_LIST, payload)
        except TaskQueueUnavailableError:
            log.warning("Очередь не приняла повторный импорт: его отправит следующий обход")
            return False
        log.info("Импорт прайса отправлен заново", price_list_id=str(price_list_id))
        return True
