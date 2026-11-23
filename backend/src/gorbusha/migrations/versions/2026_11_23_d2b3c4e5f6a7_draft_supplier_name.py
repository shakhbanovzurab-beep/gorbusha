"""A draft line carries its supplier's name for the store's own screens (G2.2)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "d2b3c4e5f6a7"
down_revision: str | None = "c1a2b3d4e5f6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """The store cannot read another account's name through RLS, so the line keeps it."""
    del scope
    op.add_column(
        "order_draft_items",
        sa.Column("supplier_name", sa.Text(), server_default="", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_order_draft_items_supplier_name_length"),
        "order_draft_items",
        "length(supplier_name) BETWEEN 0 AND 120",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the snapshot name."""
    del scope
    op.drop_constraint(
        op.f("ck_order_draft_items_supplier_name_length"), "order_draft_items", type_="check"
    )
    op.drop_column("order_draft_items", "supplier_name")
