"""One running computation per key in a process; everyone who asks meanwhile shares its result.

An expensive value that many requests want at once — a prepared catalogue right after an
import — must be computed once, not once per request: every extra copy costs the processor
and the memory again, and enough of them stop the process. A caller that goes away does not
cancel the work the others are waiting for.

This coordinates one process. Between processes a distributed lock does the same job.
"""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any


class SingleFlight[Result]:
    """Shares the result, or the failure, of one computation between its callers."""

    def __init__(self) -> None:
        self._running: dict[str, asyncio.Task[Result]] = {}

    async def run(self, key: str, work: Callable[[], Coroutine[Any, Any, Result]]) -> Result:
        """The result of the computation running under `key`, started now if there is none."""
        task = self._running.get(key)
        if task is None:
            task = asyncio.create_task(work(), name=f"single-flight {key}")
            self._running[key] = task
            task.add_done_callback(lambda done: self._finished(key, done))
        return await asyncio.shield(task)

    def _finished(self, key: str, task: asyncio.Task[Result]) -> None:
        self._running.pop(key, None)
        if not task.cancelled():
            # Ошибку получают ожидающие; если ушли все, она не должна остаться «непрочитанной».
            task.exception()
