"""The link from a showcase request to its platform «Продажи -> API» order (G11.1)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    runs_in,
)

revision: str = "g0b1c2d3e4f5"
down_revision: str | None = "f9a0b1c2d3e4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Remember which platform order mirrors a request, so its status reaches the buyer."""
    del scope
    op.add_column("shop_orders", sa.Column("platform_order_id", sa.Uuid(), nullable=True))
    op.create_index(
        "uq_shop_orders_platform_order",
        "shop_orders",
        ["platform_order_id"],
        unique=True,
        postgresql_where=sa.text("platform_order_id IS NOT NULL"),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the mirror link; the platform orders themselves stay."""
    del scope
    op.drop_index("uq_shop_orders_platform_order", table_name="shop_orders")
    op.drop_column("shop_orders", "platform_order_id")
