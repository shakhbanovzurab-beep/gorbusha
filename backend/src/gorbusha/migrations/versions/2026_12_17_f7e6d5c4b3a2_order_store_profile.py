"""Store profile, address and Telegram snapshot on orders (2026-12-17)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "f7e6d5c4b3a2"
down_revision: str | None = "c7d9e1f3a5b2"
branch_labels: str | None = None
depends_on: str | None = None

FIELDS = (
    ("store_profile", 300),
    ("store_address", 300),
    ("store_telegram", 64),
)

BACKFILL = """
UPDATE orders AS o
SET store_profile = COALESCE(sp.profile, ''),
    store_address = COALESCE(org.address, ''),
    store_telegram = COALESCE(sp.telegram_username, '')
FROM organizations AS org
LEFT JOIN store_profiles AS sp ON sp.org_id = org.id
WHERE org.id = o.org_id
"""


def upgrade(scope: MigrationScope) -> None:
    """Add the missing store contact fields and fill them from the current store card."""
    del scope
    for field, limit in FIELDS:
        op.add_column("orders", sa.Column(field, sa.Text(), server_default="", nullable=False))
        op.create_check_constraint(
            op.f(f"ck_orders_{field}_length"), "orders", f"length({field}) <= {limit}"
        )
    op.execute(sa.text(BACKFILL))


def downgrade(scope: MigrationScope) -> None:
    """Remove the store card snapshot columns."""
    del scope
    for field, _limit in reversed(FIELDS):
        op.drop_constraint(op.f(f"ck_orders_{field}_length"), "orders", type_="check")
        op.drop_column("orders", field)
