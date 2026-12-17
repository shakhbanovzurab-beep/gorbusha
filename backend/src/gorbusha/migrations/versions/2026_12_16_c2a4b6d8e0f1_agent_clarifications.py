"""Clarifying questions that pause a run and resume it after the person answers (Leo §5.3, §8.2)."""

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

revision: str = "c2a4b6d8e0f1"
down_revision: str | None = "f9d8c7b6a5e4"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "agent_clarifications"
PROGRESS = "agent_run_progress"


def upgrade(scope: MigrationScope) -> None:
    """Create the personal clarification table and the progress resume column."""
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("call_id", sa.Text(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("options", postgresql.JSONB(), nullable=False),
        sa.Column("allow_free_text", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("status", sa.Text(), server_default="proposed", nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("taint", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "taint_sources",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('proposed', 'answered', 'expired', 'superseded')",
            name=op.f("ck_agent_clarifications_status_known"),
        ),
        sa.CheckConstraint(
            "jsonb_array_length(options) BETWEEN 2 AND 5",
            name=op.f("ck_agent_clarifications_options_count"),
        ),
        sa.CheckConstraint(
            "taint BETWEEN 0 AND 2", name=op.f("ck_agent_clarifications_taint_level")
        ),
        sa.CheckConstraint(
            "(status = 'answered') = (answer IS NOT NULL AND answered_at IS NOT NULL)",
            name=op.f("ck_agent_clarifications_answered_has_text"),
        ),
        sa.ForeignKeyConstraint(
            ["thread_id"],
            ["agent_threads.id"],
            ondelete="CASCADE",
            name=op.f("fk_agent_clarifications_thread_id_agent_threads"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_clarifications")),
    )
    op.create_index(op.f("ix_agent_clarifications_run"), TABLE, ["run_id"])
    op.create_index(op.f("ix_agent_clarifications_thread"), TABLE, ["thread_id"])
    op.create_index(
        "ix_agent_clarifications_proposed",
        TABLE,
        ["user_id", "created_at"],
        postgresql_where=sa.text("status = 'proposed'"),
    )
    enable_user_isolation(TABLE)
    grant_to_application(scope, TABLE)
    grant_to_sweeper(TABLE, ("SELECT",))
    op.add_column(PROGRESS, sa.Column("resumed_clarification_id", sa.Uuid(), nullable=True))


def downgrade(scope: MigrationScope) -> None:
    """Remove the clarification table and the progress column."""
    op.drop_column(PROGRESS, "resumed_clarification_id")
    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    disable_user_isolation(TABLE)
    op.drop_index("ix_agent_clarifications_proposed", table_name=TABLE)
    op.drop_index(op.f("ix_agent_clarifications_thread"), table_name=TABLE)
    op.drop_index(op.f("ix_agent_clarifications_run"), table_name=TABLE)
    op.drop_table(TABLE)
