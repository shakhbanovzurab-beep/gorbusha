"""What a prepared catalogue compares with the database: a fingerprint of its state.

The moment of a listing's change is taken when its writer starts and becomes visible when it
commits, so writers of different suppliers commit out of order: a long import may appear
after a later short edit and leave the newest moment where it was. The newest moment alone
would call the old snapshot current and the market would keep the old prices. The sum of the
moments moves with every changed row in whatever order the writers commit.
"""

import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Final

from sqlalchemy import ColumnElement, Select, Text, cast, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

# Курсор читает по столько строк: разбор одной порции занимает event loop на 10–20 мс, а
# разбор всего каталога разом — на полсекунды.
READ_BATCH: Final = 1_000
AGE_ORIGIN: Final = datetime(2026, 1, 1, tzinfo=UTC)


def change_total(
    updated_at: ColumnElement[Any] | InstrumentedAttribute[Any],
) -> ColumnElement[Any]:
    """The sum of the rows' ages since a fixed day, as text: it only has to differ."""
    # Интервалы складываются быстрее чисел; текстом — потому что сумма дней по большому каталогу
    # не помещается в `timedelta`.
    return cast(func.sum(updated_at - AGE_ORIGIN), Text)


def state_fingerprint(rows: Sequence[Sequence[Any]]) -> str:
    """One string that differs whenever any value of the state's rows differs."""
    state = "\n".join("\x1f".join(str(value) for value in row) for row in rows)
    return hashlib.sha256(state.encode()).hexdigest()


async def read_in_batches(session: AsyncSession, statement: Select[Any]) -> list[Sequence[Any]]:
    """Every row of a statement, read so that the process keeps serving other requests."""
    result = await session.stream(statement, execution_options={"yield_per": READ_BATCH})
    rows: list[Sequence[Any]] = []
    async for batch in result.partitions():
        rows.extend(batch)
    return rows
