"""Per-tool read counters that stop repeated searches without blocking real work.

A turn keeps its exact calls distinct by fingerprint; this guard covers different arguments
to the same read tool. After a few successful calls the model is reminded to use what it
already has; at the hard limit the tool is refused and the turn is asked to answer.
"""

import asyncio
from dataclasses import dataclass, field
from typing import Final, cast

from pydantic import JsonValue

SOFT_REPEATED_READS: Final = 6
HARD_REPEATED_READS: Final = 10


@dataclass
class ReadRepeats:
    """Successful read calls by tool, with the warning and stop flags a checkpoint keeps."""

    _counts: dict[str, int] = field(default_factory=dict)
    _warned: set[str] = field(default_factory=set)
    warning: str | None = None
    limit_reached: bool = False
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    async def begin(self, name: str) -> int | None:
        """Reserve one read call; None when this tool already reached its hard limit."""
        async with self._lock:
            used = self._counts.get(name, 0)
            if used >= HARD_REPEATED_READS:
                self.limit_reached = True
                return None
            self._counts[name] = used + 1
            return used + 1

    async def end(self, name: str, *, succeeded: bool) -> bool:
        """Release a failed reservation or keep a success; True once it crosses the soft mark."""
        async with self._lock:
            count = self._counts.get(name, 0)
            if not succeeded:
                if count <= 1:
                    self._counts.pop(name, None)
                else:
                    self._counts[name] = count - 1
                return False
            if count >= SOFT_REPEATED_READS and name not in self._warned:
                self._warned.add(name)
                self.warning = name
                return True
            return False

    def clear_warning(self) -> None:
        """The reminder entered the next model request; do not repeat it every round."""
        self.warning = None

    def snapshot(self) -> dict[str, JsonValue]:
        """The guard state for a segment checkpoint."""
        return {
            "counts": cast("JsonValue", dict(self._counts)),
            "warned": cast("JsonValue", sorted(self._warned)),
            "warning": self.warning,
            "limit_reached": self.limit_reached,
        }

    def restore(self, state: dict[str, JsonValue]) -> None:
        """Restore a segment checkpoint's counters and flags."""
        raw_counts = state.get("counts")
        self._counts = (
            {str(name): int(count) for name, count in raw_counts.items() if isinstance(count, int)}
            if isinstance(raw_counts, dict)
            else {}
        )
        raw_warned = state.get("warned")
        self._warned = (
            {item for item in raw_warned if isinstance(item, str)}
            if isinstance(raw_warned, list)
            else set()
        )
        warning = state.get("warning")
        self.warning = warning if isinstance(warning, str) else None
        self.limit_reached = state.get("limit_reached") is True
