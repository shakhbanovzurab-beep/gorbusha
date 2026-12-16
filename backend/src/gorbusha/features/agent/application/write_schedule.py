"""Running independent writes in parallel with ordered, conflict-free dependencies (Leo §8.3).

Each prepared write names the targets it changes. Writes whose targets do not overlap run at
once, bounded by the process's database bulkhead; two writes that share a target run in the
model's call order, so a dependent change always sees the earlier one's effect and never races
it. Results come back in the calls' order whatever order the writes finish in.
"""

import asyncio
from collections.abc import Callable, Coroutine, Sequence
from dataclasses import dataclass
from typing import Final

WRITE_PARALLELISM: Final = 4


@dataclass(frozen=True, slots=True)
class ScheduledResult[R]:
    """A call's result or the unexpected error that stopped its task."""

    value: R | None = None
    error: BaseException | None = None


async def run_independent[R](
    locks: Sequence[frozenset[str]],
    run_one: Callable[[int], Coroutine[object, object, R]],
    *,
    limit: int = WRITE_PARALLELISM,
) -> list[ScheduledResult[R]]:
    """Run calls with disjoint target locks concurrently, preserving order on conflicts."""
    count = len(locks)
    if count == 0:
        return []
    remaining = [{j for j in range(index) if locks[index] & locks[j]} for index in range(count)]
    dependents: list[list[int]] = [[] for _ in range(count)]
    for index, deps in enumerate(remaining):
        for dep in deps:
            dependents[dep].append(index)
    return await _drive(count, remaining, dependents, run_one, max(limit, 1))


async def _drive[R](
    count: int,
    remaining: list[set[int]],
    dependents: list[list[int]],
    run_one: Callable[[int], Coroutine[object, object, R]],
    limit: int,
) -> list[ScheduledResult[R]]:
    ready: list[int] = [index for index in range(count) if not remaining[index]]
    results: list[ScheduledResult[R]] = [ScheduledResult() for _ in range(count)]
    running: dict[asyncio.Task[R], int] = {}
    try:
        while ready or running:
            while ready and len(running) < limit:
                index = ready.pop(0)
                running[asyncio.create_task(run_one(index))] = index
            done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                index = running.pop(task)
                try:
                    results[index] = ScheduledResult(value=task.result())
                except asyncio.CancelledError:
                    raise
                except BaseException as error:  # noqa: BLE001 — kept per call for the round
                    results[index] = ScheduledResult(error=error)
                for later in dependents[index]:
                    remaining[later].discard(index)
                    if not remaining[later]:
                        ready.append(later)
        return results
    finally:
        if running:
            for task in running:
                task.cancel()
            await asyncio.gather(*running, return_exceptions=True)
