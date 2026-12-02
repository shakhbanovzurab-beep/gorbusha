"""An open order remembers its Idempotency-Key and request print (G5.3).

The API answer cache alone could not stop a duplicate when the process died between
creating the order and storing the answer. The order now carries the key and the print of
the request that created it, under a unique index, so a retry finds the order itself and a
reused key with another body is refused. Existing rows stay null and are not rewritten.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "b7f3c1d2e9a4"
down_revision: str | None = "c7d8e9f0a1b2"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the request print to the answer cache and the key to the order."""
    del scope
    op.add_column("api_idempotency", sa.Column("request_hash", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_api_idempotency_request_hash",
        "api_idempotency",
        "request_hash IS NULL OR length(request_hash) = 64",
    )
    op.add_column("orders", sa.Column("api_idempotency_key", sa.Text(), nullable=True))
    op.add_column("orders", sa.Column("api_idempotency_hash", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_orders_api_idempotency_key",
        "orders",
        "api_idempotency_key IS NULL OR length(api_idempotency_key) BETWEEN 1 AND 128",
    )
    op.create_check_constraint(
        "ck_orders_api_idempotency_hash",
        "orders",
        "api_idempotency_hash IS NULL OR length(api_idempotency_hash) = 64",
    )
    op.create_index(
        "uq_orders_api_idempotency",
        "orders",
        ["org_id", "api_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("api_idempotency_key IS NOT NULL"),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the order columns and the answer cache print."""
    del scope
    op.drop_index("uq_orders_api_idempotency", table_name="orders")
    op.drop_constraint("ck_orders_api_idempotency_hash", "orders", type_="check")
    op.drop_constraint("ck_orders_api_idempotency_key", "orders", type_="check")
    op.drop_column("orders", "api_idempotency_hash")
    op.drop_column("orders", "api_idempotency_key")
    op.drop_constraint("ck_api_idempotency_request_hash", "api_idempotency", type_="check")
    op.drop_column("api_idempotency", "request_hash")
