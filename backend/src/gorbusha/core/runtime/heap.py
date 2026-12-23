"""The cyclic garbage collector tuned for a long-running process (ADR 0065).

A process imports every slice and builds its apps before it serves: hundreds of thousands
of objects that live as long as it does. Each full pass of the cyclic collector walks them
all — about 300 ms on the composed API — and pauses whatever request runs then. Once the
role has started, the startup garbage is collected and the rest frozen, so later passes
walk only what the work itself allocates.

How often the passes come is the second half. One page of orders or products allocates tens of
thousands of short-lived objects, which the default threshold of 2 000 turned into two full passes
a second, 70 ms each. With 20 000 the load stand's mixed reads (10 people, one processor) went from
26.9 to 32.8 requests a second and their p95 from 962 to 682 ms, for 5 MB more memory.
"""

import gc
from typing import Final

import structlog

# Столько новых объектов накапливается до прохода по молодым; старшие поколения — как в CPython.
YOUNG_OBJECTS: Final = 20_000
OLDER_PASSES: Final = 10
log = structlog.stdlib.get_logger(__name__)


def space_out_collections() -> None:
    """Let a request's short-lived objects die by reference counting, without a pass over them."""
    gc.set_threshold(YOUNG_OBJECTS, OLDER_PASSES, OLDER_PASSES)


def freeze_startup_heap() -> int:
    """Collect the startup garbage and freeze what lives on; how many objects were frozen."""
    gc.collect()
    gc.freeze()
    frozen = gc.get_freeze_count()
    log.info("Куча старта заморожена для сборщика", frozen_objects=frozen)
    return frozen
