"""The decisions model the operator chose (ADR 0069, amended 2026-12-11).

One row, key `jev`: the pinned OpenRouter model every policy asks. Without a row the
process's `DECISIONS_JEV_MODEL` answers, as before. Only the application role reads and
writes it.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope, grant_to_application

revision: str = "c0a1b2c3d4e5"
down_revision: str | None = "b9e0f1a2c3d4"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Create the one-row table of the decisions model."""
    op.create_table(
        "decision_model",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column(
            "chosen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_decision_model")),
        sa.CheckConstraint("key = 'jev'", name=op.f("key_jev")),
        sa.CheckConstraint("model ~ '^[a-z0-9_.-]+/[a-z0-9_.-]+$'", name=op.f("model_form")),
    )
    grant_to_application(scope, "decision_model", ("SELECT", "INSERT", "UPDATE"))


def downgrade(scope: MigrationScope) -> None:
    """Drop the table: the pinned fallback answers again."""
    del scope
    op.drop_table("decision_model")
