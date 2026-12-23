"""How much of large request bodies a process holds in memory at one time.

FastAPI reads and parses a declared body before any dependency runs, so before anyone is
authenticated. One 30 MB body costs about 90 MB while it is parsed, and four at once
stopped a process with the production memory limit. The budget bounds their sum: a large
body waits for its turn before the first byte is read, and after `BODY_WAIT` the client is
asked to come back. Ordinary requests are far below `FREE_BODY_BYTES` and never wait.
"""

import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

FREE_BODY_BYTES: Final = 256 * 1024
BODY_BUDGET_BYTES: Final = 32 * 1024 * 1024
BODY_WAIT: Final = timedelta(seconds=5)


class BodyBudgetExhaustedError(Exception):
    """Other large bodies held the budget for the whole wait."""


@dataclass(frozen=True, slots=True)
class _Waiter:
    weight: int
    admitted: asyncio.Future[None]


class BodyBudget:
    """A weighted semaphore over the bytes of large bodies; waiters are served in order."""

    def __init__(self, capacity: int = BODY_BUDGET_BYTES, wait: timedelta = BODY_WAIT) -> None:
        self._capacity = capacity
        self._wait = wait
        self._held = 0
        self._waiting: deque[_Waiter] = deque()

    async def acquire(self, size: int) -> int:
        """Hold the budget for a body of `size` bytes; the answer is what to release."""
        weight = min(size, self._capacity)
        if not self._waiting and self._held + weight <= self._capacity:
            self._held += weight
            return weight
        waiter = _Waiter(weight, asyncio.get_running_loop().create_future())
        self._waiting.append(waiter)
        try:
            async with asyncio.timeout(self._wait.total_seconds()):
                await waiter.admitted
        except TimeoutError as error:
            self._leave(waiter)
            raise BodyBudgetExhaustedError from error
        except asyncio.CancelledError:
            self._leave(waiter)
            raise
        return weight

    def release(self, weight: int) -> None:
        """Give back what `acquire` returned and let the next bodies in."""
        self._held -= weight
        while self._waiting:
            waiter = self._waiting[0]
            if waiter.admitted.done():
                # Ушёл, не дождавшись: отмена ожидания отменяет и его очередь.
                self._waiting.popleft()
                continue
            if self._held + waiter.weight > self._capacity:
                return
            self._waiting.popleft()
            self._held += waiter.weight
            waiter.admitted.set_result(None)

    def _leave(self, waiter: _Waiter) -> None:
        """Forget a waiter that gave up, even when its turn came at that very moment."""
        came = waiter.admitted.done() and not waiter.admitted.cancelled()
        waiter.admitted.cancel()
        self.release(waiter.weight if came else 0)
