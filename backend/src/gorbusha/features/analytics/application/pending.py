"""The days a dashboard projection must rebuild (G6.1).

An event handler writes one marker for the order's business day; a redelivered event writes
the same row again, so the mark can never double-count. The rebuild task consumes a marker
only if it is the one it read, so a change that lands during a rebuild stays pending.
"""

from datetime import date, datetime
from typing import Final, NamedTuple

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.analytics.infrastructure.records import ProjectionState

PENDING_PREFIX: Final = "pending:"


class PendingDay(NamedTuple):
    """A marker as the rebuild read it, with the moment that makes a repeat distinct."""

    name: str
    day: date
    marked_at: datetime


def _name(day: date) -> str:
    return f"{PENDING_PREFIX}{day.isoformat()}"


def day_of_name(name: str) -> date:
    """The business day a marker names."""
    return date.fromisoformat(name.removeprefix(PENDING_PREFIX))


async def mark_pending(session: AsyncSession, day: date, at: datetime) -> None:
    """Mark one business day dirty in the caller's transaction; a repeat keeps one row."""
    statement = insert(ProjectionState).values(
        name=_name(day), cursor=day.isoformat(), state="pending", detail={}, updated_at=at
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[ProjectionState.name],
            set_={"state": "pending", "updated_at": at},
        )
    )


async def pending_days(session: AsyncSession, limit: int = 10) -> list[PendingDay]:
    """The oldest pending days, as the rebuild claims them."""
    rows = (
        await session.scalars(
            select(ProjectionState)
            .where(
                ProjectionState.state == "pending",
                ProjectionState.name.like(f"{PENDING_PREFIX}%"),
            )
            .order_by(ProjectionState.updated_at, ProjectionState.name)
            .limit(limit)
        )
    ).all()
    return [PendingDay(row.name, day_of_name(row.name), row.updated_at) for row in rows]


async def clear_pending(session: AsyncSession, marker: PendingDay) -> None:
    """Drop a marker only if no later change moved it."""
    await session.execute(
        delete(ProjectionState).where(
            ProjectionState.name == marker.name,
            ProjectionState.updated_at == marker.marked_at,
        )
    )
