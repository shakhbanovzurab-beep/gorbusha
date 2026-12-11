"""Add the admin dashboard's daily metrics JSON (ADR 0091).

The nightly ecosystem rebuild already reads both homes as the sweeper. It now also stores
sales, people, Leo and storage facts in one JSONB column, so the admin API reads platform
data only and never opens business tables under row-level security.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "z2c3d4e5f6a7"
down_revision: str | None = "z1a2b3c4d5e6"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Add the metrics document; existing days get an empty object and rebuild on schedule."""
    del scope
    op.add_column(
        "analytics_ecosystem_daily",
        sa.Column(
            "metrics",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade(scope: MigrationScope) -> None:
    """Drop the metrics document; the projection's columns stay."""
    del scope
    op.drop_column("analytics_ecosystem_daily", "metrics")
