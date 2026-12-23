"""One computation per key: shared result, shared failure, independent callers."""

import asyncio
from http import HTTPStatus

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.runtime.single_flight import SingleFlight


class Work:
    """Counts its runs and answers when the test lets it."""

    def __init__(self, failure: Exception | None = None) -> None:
        self.runs = 0
        self.release = asyncio.Event()
        self._failure = failure

    async def __call__(self) -> int:
        self.runs += 1
        await self.release.wait()
        if self._failure is not None:
            raise self._failure
        return self.runs


async def test_everyone_who_asks_meanwhile_shares_one_run() -> None:
    flights: SingleFlight[int] = SingleFlight()
    work = Work()
    callers = [asyncio.create_task(flights.run("market", work)) for _ in range(20)]
    await asyncio.sleep(0)
    work.release.set()
    assert await asyncio.gather(*callers) == [1] * 20
    assert await flights.run("market", work) == 2, "после завершения считается заново"


async def test_different_keys_run_side_by_side() -> None:
    flights: SingleFlight[int] = SingleFlight()
    first, second = Work(), Work()
    callers = [
        asyncio.create_task(flights.run("supplier.1", first)),
        asyncio.create_task(flights.run("supplier.2", second)),
    ]
    await asyncio.sleep(0)
    second.release.set()
    assert await callers[1] == 1
    assert not callers[0].done()
    first.release.set()
    assert await callers[0] == 1


async def test_a_caller_that_leaves_does_not_stop_the_others() -> None:
    flights: SingleFlight[int] = SingleFlight()
    work = Work()
    leaving = asyncio.create_task(flights.run("market", work))
    staying = asyncio.create_task(flights.run("market", work))
    await asyncio.sleep(0)
    leaving.cancel()
    with pytest.raises(asyncio.CancelledError):
        await leaving
    work.release.set()
    assert await staying == 1


async def test_a_failure_reaches_every_caller_and_is_not_kept() -> None:
    flights: SingleFlight[int] = SingleFlight()
    work = Work(AppError("database_unavailable", HTTPStatus.SERVICE_UNAVAILABLE))
    callers = [asyncio.create_task(flights.run("market", work)) for _ in range(3)]
    await asyncio.sleep(0)
    work.release.set()
    results = await asyncio.gather(*callers, return_exceptions=True)
    assert [type(result) for result in results] == [AppError] * 3
    healthy = Work()
    healthy.release.set()
    assert await flights.run("market", healthy) == 1
