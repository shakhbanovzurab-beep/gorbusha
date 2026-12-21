"""The store's uploaded price lists and the manual goods they brought (2026-12-21)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
)

revision: str = "a7c9e1f3b5d7"
down_revision: str | None = "f3a7c2d9e4b1"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "store_price_lists"
LINKS = "store_price_list_products"


def upgrade(scope: MigrationScope) -> None:
    """Create the store price lists and their product links."""
    _create_price_lists(scope)
    _create_links(scope)


def _create_price_lists(scope: MigrationScope) -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("file_key", sa.Text(), nullable=False),
        sa.Column("file_size", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("status", sa.Text(), server_default="processing", nullable=False),
        sa.Column("items_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_price_lists")),
        sa.CheckConstraint(
            "status IN ('processing', 'ready', 'failed')",
            name=op.f("ck_store_price_lists_status_known"),
        ),
        sa.CheckConstraint(
            "file_size >= 0", name=op.f("ck_store_price_lists_file_size_not_negative")
        ),
        sa.CheckConstraint(
            "items_count >= 0", name=op.f("ck_store_price_lists_items_count_not_negative")
        ),
        sa.CheckConstraint(
            "length(file_name) BETWEEN 1 AND 500",
            name=op.f("ck_store_price_lists_file_name_length"),
        ),
        sa.CheckConstraint(
            "length(file_key) BETWEEN 1 AND 1024",
            name=op.f("ck_store_price_lists_file_key_length"),
        ),
        sa.CheckConstraint(
            "error_code IS NULL OR length(error_code) <= 120",
            name=op.f("ck_store_price_lists_error_code_length"),
        ),
    )
    op.create_index(op.f("ix_store_price_lists_org_uploaded"), TABLE, ["org_id", "uploaded_at"])
    enable_company_isolation(TABLE)
    grant_to_application(scope, TABLE, APPLICATION_WRITES)
    grant_to_sweeper(TABLE, ("SELECT",))


def _create_links(scope: MigrationScope) -> None:
    op.create_table(
        LINKS,
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("price_list_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint(
            "price_list_id", "product_id", name=op.f("pk_store_price_list_products")
        ),
        sa.ForeignKeyConstraint(
            ["price_list_id"],
            ["store_price_lists.id"],
            name=op.f("fk_store_price_list_products_price_list_id_store_price_lists"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["store_products.id"],
            name=op.f("fk_store_price_list_products_product_id_store_products"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_store_price_list_products_org_product"),
        LINKS,
        ["org_id", "product_id"],
    )
    op.create_index(
        op.f("ix_store_price_list_products_org_list"),
        LINKS,
        ["org_id", "price_list_id"],
    )
    enable_company_isolation(LINKS)
    grant_to_application(scope, LINKS, APPLICATION_WRITES)
    grant_to_sweeper(LINKS, ("SELECT",))


def downgrade(scope: MigrationScope) -> None:
    """Drop the store price lists and their links."""
    revoke_from_sweeper(LINKS)
    revoke_from_application(scope, LINKS)
    disable_company_isolation(LINKS)
    op.drop_index(op.f("ix_store_price_list_products_org_list"), table_name=LINKS)
    op.drop_index(op.f("ix_store_price_list_products_org_product"), table_name=LINKS)
    op.drop_table(LINKS)

    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    disable_company_isolation(TABLE)
    op.drop_index(op.f("ix_store_price_lists_org_uploaded"), table_name=TABLE)
    op.drop_table(TABLE)
