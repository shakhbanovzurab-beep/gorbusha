"""The answer of an open write, replayed by its account and Idempotency-Key (G5.3)."""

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

revision: str = "f1e2d3c4b5a6"
down_revision: str | None = "e9c0d1e2f3a4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the replay table and open it to the account."""
    op.create_table(
        "api_idempotency",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("status", sa.Integer(), nullable=False),
        sa.Column("body", sa.dialects.postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("account_id", "key", name=op.f("pk_api_idempotency")),
        sa.CheckConstraint(
            "length(key) BETWEEN 1 AND 128", name=op.f("ck_api_idempotency_key_length")
        ),
        sa.CheckConstraint(
            "length(path) BETWEEN 1 AND 512", name=op.f("ck_api_idempotency_path_length")
        ),
    )
    enable_company_isolation("api_idempotency", column="account_id")
    grant_to_application(scope, "api_idempotency", APPLICATION_WRITES)
    grant_to_sweeper("api_idempotency", ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the replay table."""
    revoke_from_sweeper("api_idempotency")
    revoke_from_application(scope, "api_idempotency")
    disable_company_isolation("api_idempotency")
    op.drop_table("api_idempotency")
