"""Taking a Telegram update exactly as often as it should be: once.

Telegram delivers updates of one bot over up to forty parallel connections, repeats an update
the server did not accept, and after a week of silence numbers updates from a new random
start. A single "highest update seen" therefore loses updates: a message that arrives behind
a later one, every message after a quiet week, every message of another bot connected in the
first one's place. So each update is remembered by its own key in the effect ledger, and
`last_update_id` is only the place polling continues from.

An update that fails because the database or Valkey is away is refused, and Telegram or the
next poll brings it again. An update that breaks its handler is logged and remembered: left
unanswered it would come back forever and hold everything queued behind it.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any, Final
from uuid import UUID

import structlog
from pydantic import BaseModel

from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.ledger import EffectKey, EffectLedger, EffectScope
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.locks import DistributedLocks, LockOutagePolicy
from gorbusha.features.api_access.infrastructure.records import TelegramConnectionRecord

# Telegram хранит неполученное обновление 24 ч; ключ переживает любой повтор.
UPDATES: Final = EffectScope("api_access.telegram_update", timedelta(days=2))
# Дольше самого долгого ответа помощника витрины; упавший процесс освободит обновление сам.
PROCESSING: Final = timedelta(minutes=3)
# После недели без обновлений Telegram начинает нумерацию со случайного числа.
NUMBERING_LIVES: Final = timedelta(days=6)
log = structlog.stdlib.get_logger(__name__)


class UpdateTaken(BaseModel):
    """What the ledger keeps of an update: that it was taken."""

    taken: bool = True


@dataclass(frozen=True, slots=True)
class IncomingUpdate:
    """One update of one bot; `bot_id` is in its name, numbers of two bots may coincide."""

    account_id: UUID
    bot_id: str
    update_id: int

    @property
    def name(self) -> str:
        return f"{self.account_id}.{self.bot_id}.{self.update_id}"


def bot_id_of(token: str) -> str:
    """The bot's own number: the token is `<number>:<secret>`, and only the number is kept."""
    return token.partition(":")[0]


def update_id_of(update: dict[str, Any]) -> int | None:
    """The update's number; None when the body is not an update."""
    value = update.get("update_id")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def polling_offset(last_update_id: int, last_update_at: datetime | None, now: datetime) -> int:
    """Where polling continues; 0 asks for the oldest update when the numbering may be new."""
    if last_update_at is None or now - last_update_at >= NUMBERING_LIVES:
        return 0
    return last_update_id + 1


class TelegramInbox:
    """Runs the handler of an update once, however often and in whatever order it comes."""

    def __init__(
        self,
        transactions: Transactions,
        effects: EffectLedger,
        locks: DistributedLocks,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._effects = effects
        self._locks = locks
        self._clock = clock

    async def take(self, incoming: IncomingUpdate, handle: Callable[[], Awaitable[None]]) -> None:
        """Handle the update unless it was handled; a repeat during the work is refused."""
        # Valkey недоступен — работаем без замка: повтор отсечёт журнал, как только первая
        # обработка закончится.
        async with self._locks.hold(
            f"telegram_update.{incoming.name}", ttl=PROCESSING, outage=LockOutagePolicy.FAIL_OPEN
        ) as lease:
            if lease is None:
                raise AppError("telegram_update_in_progress", HTTPStatus.CONFLICT)
            if await self._taken(incoming):
                return
            try:
                await handle()
            except DatabaseUnavailableError:
                raise
            except Exception:
                # Граница одного обновления: повтор сломал бы обработчик снова и держал очередь.
                log.exception(
                    "Обновление Telegram не обработано и пропущено",
                    account_id=str(incoming.account_id),
                    update_id=incoming.update_id,
                )
            await self._remember(incoming)

    async def _taken(self, incoming: IncomingUpdate) -> bool:
        async with self._transactions.begin(
            TenancyScope(org_id=incoming.account_id), read_only=True
        ) as session:
            stored = await self._effects.recorded(
                session, EffectKey(UPDATES, incoming.name), UpdateTaken
            )
        return stored is not None

    async def _remember(self, incoming: IncomingUpdate) -> None:
        now = self._clock()
        async with self._transactions.begin(TenancyScope(org_id=incoming.account_id)) as session:

            async def advance() -> UpdateTaken:
                record = await session.get(
                    TelegramConnectionRecord, incoming.account_id, with_for_update=True
                )
                if record is not None:
                    restarted = polling_offset(record.last_update_id, record.last_update_at, now)
                    if restarted == 0 or incoming.update_id > record.last_update_id:
                        record.last_update_id = incoming.update_id
                    record.last_update_at = now
                return UpdateTaken()

            await self._effects.once(
                session, EffectKey(UPDATES, incoming.name), UpdateTaken, advance
            )
