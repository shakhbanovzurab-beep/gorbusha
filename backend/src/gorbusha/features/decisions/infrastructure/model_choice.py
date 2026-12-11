"""The Jev model the operator chose for decisions (ADR 0069, amended 2026-12-11).

One row, key `jev`: the pinned model every policy asks. Without a row the process's
`DECISIONS_JEV_MODEL` answers. A deciding process reads the row at most twice a minute,
so a choice reaches every process within 30 seconds; a database that does not answer keeps
the last model read, or the fallback.
"""

import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final

import structlog
from sqlalchemy import CheckConstraint, DateTime, Text, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase, table_info
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope

KEY: Final = "jev"
CACHE_SECONDS: Final = 30.0
log = structlog.stdlib.get_logger(__name__)


class DecisionModelRow(ModelBase):
    """The pinned model of decisions, as the operator chose it."""

    __tablename__ = "decision_model"
    __table_args__ = (
        CheckConstraint(f"key = '{KEY}'", name="key_jev"),
        CheckConstraint("model ~ '^[a-z0-9_.-]+/[a-z0-9_.-]+$'", name="model_form"),
        {"info": table_info()},
    )

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    model: Mapped[str] = mapped_column(Text)
    chosen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DecisionModelChoice:
    """The model in force: the chosen one, else the process's pinned fallback."""

    def __init__(
        self,
        transactions: Transactions,
        fallback: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._transactions = transactions
        self._fallback = fallback
        self._clock = clock
        self._cached: tuple[str, float] | None = None

    async def current(self) -> str:
        """The model every policy asks now."""
        cached = self._cached
        now = self._clock()
        if cached is not None and now - cached[1] < CACHE_SECONDS:
            return cached[0]
        model = cached[0] if cached else self._fallback
        try:
            async with self._transactions.begin(TenancyScope(), read_only=True) as session:
                row = await session.get(DecisionModelRow, KEY)
            model = row.model if row is not None else self._fallback
        except Exception:  # noqa: BLE001 — недоступная база оставляет последнюю модель, а не роняет решение
            log.warning("Модель решений не прочитана из базы: беру прежнюю")
        self._cached = (model, now)
        return model

    async def choose(self, model: str) -> None:
        """Make the model the one in force for every process within 30 seconds."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope()) as session:
            await session.execute(
                insert(DecisionModelRow)
                .values(key=KEY, model=model, chosen_at=now)
                .on_conflict_do_update(
                    index_elements=[DecisionModelRow.key], set_={"model": model, "chosen_at": now}
                )
            )
        self._cached = (model, self._clock())
