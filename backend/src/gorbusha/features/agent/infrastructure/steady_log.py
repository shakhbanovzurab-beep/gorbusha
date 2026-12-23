"""A run's event log that waits out a Valkey outage (LEO-engine, stage 5).

The answer lives in the database; the log only shows it as it is written. So a Valkey that
restarts or drops the connection for some seconds must not end a turn whose model is still
writing: the events it did not take are kept here in their order and sent with the next one,
once it answers again. The server may have taken a batch whose reply was lost, so the first
send after a broken one asks for the log's last number and leaves out what is already there.
The event that closes the stream — the end, or a pause on a card — is worth waiting for: it is
tried for ten seconds, and only then the outage is the caller's; the person's stream reads the
end from the run's record instead.

A server that answers with a refusal is no outage: a number out of order means that another
worker writes this run's log, and the engine must hear it at once.
"""

import asyncio
import time
from collections.abc import Callable, Sequence
from datetime import timedelta
from typing import Final
from uuid import UUID

import structlog
from redis.exceptions import OutOfMemoryError, ReadOnlyError, ResponseError

from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.features.agent.domain.stream import StreamEvent, closes_stream
from gorbusha.features.agent.infrastructure.run_log import RunLog

# Запись занимает миллисекунды: дольше секунды ждать нечего, ответ модели не должен стоять.
SEND_LIMIT: Final = timedelta(seconds=1)
# После сбоя сервер не спрашивают на каждый кусок текста.
OUTAGE_PAUSE: Final = timedelta(milliseconds=500)
END_PATIENCE: Final = timedelta(seconds=10)
# Отказы сервера, которые проходят сами: память полна или идёт смена ведущего.
PASSING: Final = (OutOfMemoryError, ReadOnlyError)
log = structlog.stdlib.get_logger(__name__)


class SteadyLog:
    """One run's log for its engine: takes every event, sends it when the server can."""

    def __init__(
        self,
        run_log: RunLog,
        patience: timedelta = END_PATIENCE,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._log = run_log
        self._patience = patience
        self._clock = clock
        self._waiting: list[StreamEvent] = []
        # Когда сервер спросят снова; None — журнал пишется как обычно.
        self._retry_at: float | None = None
        # Отправка прервана сбоем или остановкой хода: неизвестно, что сервер успел записать.
        self._unsure = False

    async def append(self, run_id: UUID, events: Sequence[StreamEvent]) -> None:
        """Add events in their order; an outage delays them, and only the event that ends the
        stream raises it, after its patience."""
        self._waiting += events
        ends = any(closes_stream(event, followed=False) for event in events)
        give_up = self._clock() + self._patience.total_seconds()
        while True:
            if not ends and self._retry_at is not None and self._clock() < self._retry_at:
                return
            try:
                await self._send(run_id)
            except REDIS_FAILURES as error:
                self._failed(run_id, error)
                if not ends:
                    return
                if self._clock() >= give_up:
                    raise
                await asyncio.sleep(OUTAGE_PAUSE.total_seconds())
            else:
                return

    async def _send(self, run_id: UUID) -> None:
        async with asyncio.timeout(SEND_LIMIT.total_seconds()):
            if self._unsure:
                last = await self._log.last(run_id)
                taken = 0 if last is None else last.seq
                self._waiting = [event for event in self._waiting if event.seq > taken]
            self._unsure = True
            await self._log.append(run_id, self._waiting)
        if self._retry_at is not None:
            log.info("Журнал хода Leo снова пишется", run=run_id, sent=len(self._waiting))
        self._waiting, self._retry_at, self._unsure = [], None, False

    def _failed(self, run_id: UUID, error: BaseException) -> None:
        if isinstance(error, ResponseError) and not isinstance(error, PASSING):
            raise error
        if self._retry_at is None:
            log.warning(
                "Valkey не принял события хода Leo: жду его, ход продолжается",
                run=run_id,
                error_type=type(error).__name__,
            )
        self._retry_at = self._clock() + OUTAGE_PAUSE.total_seconds()
