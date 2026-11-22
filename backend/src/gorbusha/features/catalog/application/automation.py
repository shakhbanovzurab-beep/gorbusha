"""Manual catalogue recalculation: settings, a run and its history (G1.7)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.application.tasks import (
    RECOMPUTE_LISTINGS,
    CatalogTaskSender,
    RecomputePayload,
)
from gorbusha.features.catalog.infrastructure.records import CatalogAutomation, CatalogRun

SCHEDULES = frozenset({"off", "hourly", "daily", "weekly"})


@dataclass(frozen=True, slots=True)
class AutomationFacts:
    """The account's recalculation settings."""

    auto_update: bool
    schedule: str
    recalc: bool
    new_items: bool
    notify: bool
    threshold: int
    notify_new_vendors: bool


@dataclass(frozen=True, slots=True)
class AutomationPatch:
    """The settings to change; None keeps the current value."""

    auto_update: bool | None = None
    schedule: str | None = None
    recalc: bool | None = None
    new_items: bool | None = None
    notify: bool | None = None
    threshold: int | None = None
    notify_new_vendors: bool | None = None


@dataclass(frozen=True, slots=True)
class RunFacts:
    """One manual run and how it ended."""

    id: UUID
    at: datetime
    action: str
    ok: bool
    detail: str | None


class Automation:
    """Reads and writes the settings, and queues a manual recalculation."""

    def __init__(self, transactions: HomeTransactions, tasks: CatalogTaskSender) -> None:
        self._transactions = transactions
        self._tasks = tasks

    async def settings(self, home: Home, org_id: UUID) -> AutomationFacts:
        """The stored settings, or the defaults before the first save."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            row = await session.get(CatalogAutomation, org_id)
        return _facts(row)

    async def update(self, home: Home, org_id: UUID, patch: AutomationPatch) -> AutomationFacts:
        """Change the settings; auto-update without a source is refused."""
        if patch.auto_update:
            raise AppError("auto_update_unavailable", HTTPStatus.UNPROCESSABLE_ENTITY)
        if patch.schedule is not None and patch.schedule not in SCHEDULES:
            raise AppError("schedule_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if patch.threshold is not None and not 0 <= patch.threshold <= 100:
            raise AppError("threshold_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(CatalogAutomation, org_id, with_for_update=True)
            if row is None:
                row = CatalogAutomation(
                    org_id=org_id,
                    auto_update=False,
                    schedule="off",
                    recalc=True,
                    new_items=True,
                    notify=False,
                    threshold=0,
                    notify_new_vendors=False,
                    updated_at=datetime.now(UTC),
                )
                session.add(row)
            for field in (
                "schedule",
                "recalc",
                "new_items",
                "notify",
                "threshold",
                "notify_new_vendors",
            ):
                value = getattr(patch, field)
                if value is not None:
                    setattr(row, field, value)
            row.auto_update = False
            row.updated_at = datetime.now(UTC)
        return _facts(row)

    async def run(self, home: Home, org_id: UUID, user_id: UUID) -> RunFacts:
        """Queue a full recalculation and record the run; a repeat is idempotent."""
        run = CatalogRun(
            id=new_id(),
            org_id=org_id,
            at=datetime.now(UTC),
            action="recalculate",
            ok=True,
            detail="queued",
        )
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
            session.add(run)
        try:
            await self._tasks.send(
                RECOMPUTE_LISTINGS,
                RecomputePayload(home=home, org_id=org_id, user_id=user_id, markup_scope="all"),
            )
        except TaskQueueUnavailableError:
            await self._mark_failed(home, org_id, run.id)
            raise AppError("run_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from None
        return _run(run)

    async def runs(self, home: Home, org_id: UUID) -> tuple[RunFacts, ...]:
        """The latest manual runs, newest first."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = await session.scalars(
                select(CatalogRun)
                .where(CatalogRun.org_id == org_id)
                .order_by(CatalogRun.at.desc(), CatalogRun.id.desc())
                .limit(50)
            )
            return tuple(_run(row) for row in rows)

    async def _mark_failed(self, home: Home, org_id: UUID, run_id: UUID) -> None:
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(CatalogRun, run_id, with_for_update=True)
            if row is not None:
                row.ok = False
                row.detail = "queue_unavailable"


def _facts(row: CatalogAutomation | None) -> AutomationFacts:
    if row is None:
        return AutomationFacts(
            auto_update=False,
            schedule="off",
            recalc=True,
            new_items=True,
            notify=False,
            threshold=0,
            notify_new_vendors=False,
        )
    return AutomationFacts(
        row.auto_update,
        row.schedule,
        row.recalc,
        row.new_items,
        row.notify,
        row.threshold,
        row.notify_new_vendors,
    )


def _run(row: CatalogRun) -> RunFacts:
    return RunFacts(row.id, row.at, row.action, row.ok, row.detail)
