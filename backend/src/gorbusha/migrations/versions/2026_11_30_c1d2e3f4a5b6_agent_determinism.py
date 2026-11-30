"""Controlled Determinism for Leo's runs (AG-D15, 2026-11-30).

Every run keeps the versions, model route, generation parameters, seed and the fingerprints
of its prompt, context and tools. The column starts empty so the old rows and an old worker
stay readable; admission fills it, the run's end completes it.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "c1d2e3f4a5b6"
down_revision: str | None = "a8b9c0d1e2f3"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the reproducibility record to every home's runs."""
    del scope
    op.add_column(
        "agent_runs",
        sa.Column(
            "determinism",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the reproducibility record."""
    del scope
    op.drop_column("agent_runs", "determinism")
