"""A supplier's chosen offer for each country (G11.1, the overlap tool)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "h1c2d3e4f5a6"
down_revision: str | None = "g0b1c2d3e4f5"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Keep one price-list choice per country beside the product's global choice."""
    del scope
    op.add_column(
        "catalog_products",
        sa.Column(
            "country_preferences",
            JSONB,
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


def downgrade(scope: MigrationScope) -> None:
    """Drop the per-country choices; the global preferred offer stays."""
    del scope
    op.drop_column("catalog_products", "country_preferences")
