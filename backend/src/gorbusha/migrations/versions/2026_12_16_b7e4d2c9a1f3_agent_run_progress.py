"""A run's durable progress for continuation and recovery (Leo §5.3, §11.1).

A long turn is driven in bounded segments of one `agent` worker task. Progress lives in one
personal row of `agent_run_progress`: the admitted terms, the segment that may write, the
checkpoint of completed rounds and the action to resume after, if any. The row is created
with the run, advanced by a conditional update when a worker claims a segment, rewritten
only by its current segment, and deleted when the run ends or pauses on a card.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    disable_user_isolation,
    enable_user_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
)

revision: str = "b7e4d2c9a1f3"
down_revision: str | None = "957e29dbd828"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "agent_run_progress"


def upgrade(scope: MigrationScope) -> None:
    """Create the progress table, private to its person and readable by the sweep."""
    op.create_table(
        TABLE,
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("segment", sa.Integer(), server_default="0", nullable=False),
        sa.Column("terms", postgresql.JSONB(), nullable=False),
        sa.Column(
            "checkpoint",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("resumed_action_id", sa.Uuid(), nullable=True),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("segment >= 0", name=op.f("ck_agent_run_progress_segment_not_negative")),
        sa.PrimaryKeyConstraint("run_id", name=op.f("pk_agent_run_progress")),
    )
    op.create_index(op.f("ix_agent_run_progress_user"), TABLE, ["user_id"])
    enable_user_isolation(TABLE)
    grant_to_application(scope, TABLE)
    grant_to_sweeper(TABLE, ("SELECT",))


def downgrade(scope: MigrationScope) -> None:
    """Drop the progress table and its grants."""
    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    disable_user_isolation(TABLE)
    op.drop_index(op.f("ix_agent_run_progress_user"), table_name=TABLE)
    op.drop_table(TABLE)
