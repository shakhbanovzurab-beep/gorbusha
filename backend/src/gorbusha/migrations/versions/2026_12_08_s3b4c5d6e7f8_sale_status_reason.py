"""The reason of a sale's status change, such as a refund (2026-12-08)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "s3b4c5d6e7f8"
down_revision: str | None = "r2a3b4c5d6e7"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Add the free-text reason next to a changed status."""
    del scope
    op.add_column("sales", sa.Column("status_reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_sales_status_reason_length"),
        "sales",
        "status_reason IS NULL OR length(status_reason) <= 300",
    )


def downgrade(scope: MigrationScope) -> None:
    """Forget the stored reasons."""
    del scope
    op.drop_constraint(op.f("ck_sales_status_reason_length"), "sales", type_="check")
    op.drop_column("sales", "status_reason")
