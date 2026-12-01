"""Acquirer payments in the EU home: the registration invoice and its provider state.

A payment row is written once, before the provider is called, and updated by the signed
notification. The account and its subscription are activated from the notification; the
row is kept by law after an account is erased.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    MigrationScope,
    grant_to_application,
    revoke_from_application,
    runs_in,
)
from gorbusha.core.kernel.homes import Home

revision: str = "e0f1a2b3c4d5"
down_revision: str | None = "d9e0f1a2b3c4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = (Home.EU,)

STATUSES = "'pending', 'paid', 'failed', 'refunded'"
TABLE = "payment_transactions"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the payment table, open to the application alone.

    The acquirer's notification arrives without a person's scope, so the table has no
    row-level isolation: billing reads it by the provider's order id, signed by T-Bank.
    """
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("home", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), server_default="tbank", nullable=False),
        sa.Column("order_id", sa.Text(), nullable=False),
        sa.Column("payment_id", sa.Text(), nullable=True),
        sa.Column("payment_url", sa.Text(), nullable=True),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_transactions")),
        sa.UniqueConstraint("order_id", name=op.f("uq_payment_transactions_order")),
        sa.CheckConstraint(
            f"status IN ({STATUSES})", name=op.f("ck_payment_transactions_status_known")
        ),
        sa.CheckConstraint(
            "provider IN ('tbank')", name=op.f("ck_payment_transactions_provider_known")
        ),
        sa.CheckConstraint(
            "amount_minor > 0", name=op.f("ck_payment_transactions_amount_positive")
        ),
        sa.CheckConstraint(
            "length(currency) = 3", name=op.f("ck_payment_transactions_currency_length")
        ),
        sa.CheckConstraint(
            "length(order_id) BETWEEN 1 AND 64",
            name=op.f("ck_payment_transactions_order_id_length"),
        ),
    )
    op.create_index("ix_payment_transactions_account", TABLE, ["account_id", "created_at"])
    grant_to_application(scope, TABLE, APPLICATION_WRITES)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the payment table."""
    revoke_from_application(scope, TABLE)
    op.drop_index("ix_payment_transactions_account", table_name=TABLE)
    op.drop_table(TABLE)
