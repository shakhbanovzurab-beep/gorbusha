"""Telegram showcase requests live only in Sales, not in purchase orders (2026-12-16)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "957e29dbd828"
down_revision: str | None = "5d38009ab535"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Hide the old purchase-order mirrors of Telegram requests from /store/orders."""
    del scope
    op.execute(
        sa.text(
            """
            UPDATE orders AS o SET store_deleted_at = now()
            WHERE o.store_deleted_at IS NULL
              AND EXISTS (
                SELECT 1 FROM order_events AS e
                WHERE e.order_id = o.id AND e.note = 'shop_bot'
              )
            """
        )
    )


def downgrade(scope: MigrationScope) -> None:
    """Reveal the old mirrors again for a rollback of the showcase."""
    del scope
    op.execute(
        sa.text(
            """
            UPDATE orders AS o SET store_deleted_at = NULL
            WHERE o.store_deleted_at IS NOT NULL
              AND EXISTS (
                SELECT 1 FROM order_events AS e
                WHERE e.order_id = o.id AND e.note = 'shop_bot'
              )
            """
        )
    )
