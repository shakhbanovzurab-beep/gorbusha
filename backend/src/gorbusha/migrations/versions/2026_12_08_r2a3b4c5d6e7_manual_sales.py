"""A manually recorded offline sale: the sales channel grows `manual` (2026-12-08)."""

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "r2a3b4c5d6e7"
down_revision: str | None = "q1f2a3b4c5d6"
branch_labels: str | None = None
depends_on: str | None = None

CHANNELS = "'telegram', 'site', 'retail', 'api', 'manual'"


def upgrade(scope: MigrationScope) -> None:
    """Allow the cabinet's manual offline channel."""
    del scope
    name = op.f("ck_sales_channel_known")
    op.drop_constraint(name, "sales", type_="check")
    op.create_check_constraint(name, "sales", f"channel IN ({CHANNELS})")


def downgrade(scope: MigrationScope) -> None:
    """Refuse manual rows again."""
    del scope
    name = op.f("ck_sales_channel_known")
    op.drop_constraint(name, "sales", type_="check")
    op.create_check_constraint(name, "sales", "channel IN ('telegram', 'site', 'retail', 'api')")
