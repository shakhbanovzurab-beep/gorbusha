"""Calendar links may name a video room (planner upgrade).

A scheduled event can open a video room for itself; the row keeps the room's id, and the
room's invitation is resolved when the event is read. Nothing else changes.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "e4f5a6b7c8d9"
down_revision: str | None = "d3e4f5a6b7c8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

LINK_TYPES = "'room', 'meeting', 'task', 'order', 'supplier', 'store', 'user', 'note', 'event'"
OLD_LINK_TYPES = "'meeting', 'task', 'order', 'supplier', 'store', 'user', 'note', 'event'"
CONSTRAINT = "ck_calendar_events_link_type_known"
PAIR = "ck_calendar_events_link_pair"
OLD_PAIR = "(linked_type IS NULL) = (linked_id IS NULL)"
PAIR_SQL = (
    "(linked_type IS NULL AND linked_id IS NULL) OR "
    "(linked_type IS NOT NULL AND linked_id IS NOT NULL) OR "
    "(linked_type = 'room' AND linked_id IS NULL)"
)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Allow an event to point at a video room."""
    del scope
    op.drop_constraint(op.f(CONSTRAINT), "calendar_events", type_="check")
    op.create_check_constraint(
        op.f(CONSTRAINT),
        "calendar_events",
        f"linked_type IS NULL OR linked_type IN ({LINK_TYPES})",
    )
    op.drop_constraint(op.f(PAIR), "calendar_events", type_="check")
    op.create_check_constraint(op.f(PAIR), "calendar_events", PAIR_SQL)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop room links before restoring the narrower allowed set."""
    del scope
    op.execute(
        sa.text(
            "UPDATE calendar_events SET linked_type = NULL, linked_id = NULL "
            "WHERE linked_type = 'room'"
        )
    )
    op.drop_constraint(op.f(PAIR), "calendar_events", type_="check")
    op.create_check_constraint(op.f(PAIR), "calendar_events", OLD_PAIR)
    op.drop_constraint(op.f(CONSTRAINT), "calendar_events", type_="check")
    op.create_check_constraint(
        op.f(CONSTRAINT),
        "calendar_events",
        f"linked_type IS NULL OR linked_type IN ({OLD_LINK_TYPES})",
    )
