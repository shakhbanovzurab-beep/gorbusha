"""How many database round trips a sign-in costs (identity plan §3.6).

The database sits across the private network from the plane, so the count of round trips
is a large part of the sign-in's latency. A change that adds one fails this test and has to
say why.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from redis.asyncio import Redis
from sqlalchemy import event
from sqlalchemy.engine import Connection

from tests.features.identity.registration_bench import registration_bench
from tests.features.identity.test_sign_in import EMAIL, PASSWORD, account
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

# Чтение аккаунта (BEGIN, SET LOCAL, SELECT, COMMIT) и запись входа (BEGIN, SET LOCAL,
# SELECT … FOR UPDATE, вставки сессии и журнала, UPDATE, COMMIT).
SIGN_IN_ROUND_TRIPS = 11


@contextmanager
def round_trips(db: DatabaseAccess) -> Iterator[list[int]]:
    """Count statements, BEGINs and COMMITs while the block runs, in `counts[0]`."""
    counts = [0]
    listeners = []
    engine = db.databases.engine().sync_engine

    def statement(*_args: object) -> None:
        counts[0] += 1

    def boundary(_connection: Connection) -> None:
        counts[0] += 1

    for name, listener in (
        ("before_cursor_execute", statement),
        ("begin", boundary),
        ("commit", boundary),
    ):
        event.listen(engine, name, listener)
        listeners.append((engine, name, listener))
    try:
        yield counts
    finally:
        for engine, name, listener in listeners:
            event.remove(engine, name, listener)


async def test_a_sign_in_takes_a_fixed_number_of_round_trips(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(db.transactions, valkey, redis_cache) as bench:
        await account(bench, run_slot)
        # Первый вход прогревает кеш каталога, как у живого процесса.
        await bench.http.post("/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
        with round_trips(db) as counts:
            answer = await bench.http.post(
                "/v1/auth/login", json={"email": EMAIL, "password": PASSWORD}
            )

    assert answer.status_code == 200
    assert counts[0] == SIGN_IN_ROUND_TRIPS
