"""A database connection that never waits longer than the server is allowed to work.

`statement_timeout` is kept by the server, so it says nothing when the server is what went
silent: a failed-over cluster, a cut network path or a stuck pooler leaves the client waiting
for an answer that will not come, and with it a connection of the bounded pool. Keepalives do
not help either: the kernel sends none while its own data stays unacknowledged. So the client
keeps the limit too, and the kernel gives up on unacknowledged data (`TCP_USER_TIMEOUT`).
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Final, override

import psycopg
from psycopg.abc import PQGen
from psycopg.rows import TupleRow

# Запас над statement_timeout: обычно первым отвечает сервер, и причина отказа остаётся точной.
ANSWER_MARGIN: Final = timedelta(seconds=2)

type Connect = Callable[..., Awaitable[psycopg.AsyncConnection[TupleRow]]]


class SilentDatabaseError(psycopg.OperationalError):
    """The server did not answer in time; whether it did the work is unknown."""

    # Класс 08: для вызывающего это обрыв связи — 503 с Retry-After и повтор задачи.
    sqlstate = "08006"


def connecting_within(statement_timeout: timedelta) -> Connect:
    """How the engine opens connections whose every exchange ends within this limit."""
    limit = (statement_timeout + ANSWER_MARGIN).total_seconds()

    class BoundedConnection(psycopg.AsyncConnection[TupleRow]):
        """A connection that is closed when the server stays silent past the limit."""

        @override
        async def wait[Result](
            self,
            gen: PQGen[Result],
            interval: float = 0.1,
            timeout: float | None = None,
        ) -> Result:
            try:
                async with asyncio.timeout(limit):
                    return await super().wait(gen, interval, timeout)
            except TimeoutError as error:
                # Отмену драйвер уже отправил; ответ на неё или молчание — соединение не вернётся.
                self.pgconn.finish()
                raise SilentDatabaseError("база не ответила вовремя") from error

    return BoundedConnection.connect
