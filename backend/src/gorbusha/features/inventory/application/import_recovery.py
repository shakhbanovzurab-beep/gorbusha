"""The recovery of a store's price lists whose import task is lost.

A list waits in `processing` for its task, and a task can be lost: the process dies between
the commit and the queue, Valkey loses its last second, or the deliveries run out while the
database is away. The sweep sends the import again and, after the last attempt, marks the list
failed, so that the store is not left waiting. A list that is ready is not imported again.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final

import structlog
from sqlalchemy import exists, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.inventory.application.price_list_store import mark_price_list_failed
from gorbusha.features.inventory.application.tasks import (
    IMPORT_PRICE_LIST,
    ImportPriceListPayload,
    InventoryTaskSender,
)
from gorbusha.features.inventory.infrastructure.records import (
    StorePriceList,
    StorePriceListProduct,
)

BATCH: Final = 200
# Дольше всех повторов брокера и обычного разбора: задача, видимо, потеряна.
LOST_AFTER: Final = timedelta(minutes=10)
# Разбор держит воркер не дольше 30 минут: после этого ждать уже нечего.
GIVE_UP_AFTER: Final = timedelta(minutes=45)
log = structlog.stdlib.get_logger(__name__)


class ImportRecovery:
    """Sends lost imports again and closes the lists nobody will finish."""

    def __init__(
        self,
        transactions: Transactions,
        tasks: InventoryTaskSender,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._tasks = tasks
        self._clock = clock

    async def run(self) -> None:
        """One pass over every store."""
        now = self._clock()
        # Есть связанные товары — файл заменяли: повтор обязан убрать исчезнувшие строки.
        imported_before = exists().where(StorePriceListProduct.price_list_id == StorePriceList.id)
        stalled = (
            select(StorePriceList, imported_before)
            .where(
                StorePriceList.status == "processing",
                StorePriceList.uploaded_at <= now - LOST_AFTER,
            )
            .order_by(StorePriceList.uploaded_at)
            .limit(BATCH)
        )
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            lists = (await session.execute(stalled)).all()
        for record, replace in lists:
            if record.uploaded_at <= now - GIVE_UP_AFTER:
                await mark_price_list_failed(
                    self._transactions, record.org_id, record.id, record.file_key, "import_failed"
                )
                log.warning("Импорт прайса магазина не завершился", price_list_id=str(record.id))
            elif not await self._resend(record, replace=replace):
                return

    async def _resend(self, record: StorePriceList, *, replace: bool) -> bool:
        payload = ImportPriceListPayload(
            org_id=record.org_id,
            price_list_id=record.id,
            object_key=record.file_key,
            filename=record.file_name,
            replace=replace,
        )
        try:
            await self._tasks.send(IMPORT_PRICE_LIST, payload)
        except TaskQueueUnavailableError:
            log.warning("Очередь не приняла повторный импорт: его отправит следующий обход")
            return False
        log.info("Импорт прайса магазина отправлен заново", price_list_id=str(record.id))
        return True
