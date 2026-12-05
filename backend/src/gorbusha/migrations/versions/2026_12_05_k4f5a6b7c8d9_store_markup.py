"""The store's global markup over purchase prices (G11.2).

A bought good without an explicit retail price is sold at purchase plus this markup; the
Telegram showcase reads the same computed retail price. A store has at most one row.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    runs_in,
)

revision: str = "k4f5a6b7c8d9"
down_revision: str | None = "j3e4f5a6b7c8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLE = "store_markups"


def check(sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{TABLE}_{name}"))


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the markup with company isolation and grants."""
    op.create_table(
        TABLE,
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), server_default="percent", nullable=False),
        sa.Column("value", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("org_id", name=op.f("pk_store_markups")),
        check("kind IN ('percent', 'fixed')", "kind_known"),
        check("value >= 0", "value_not_negative"),
    )
    enable_company_isolation(TABLE)
    grant_to_application(scope, TABLE, APPLICATION_WRITES)
    grant_to_sweeper(TABLE, ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the markup and its grants."""
    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    disable_company_isolation(TABLE)
    op.drop_table(TABLE)
