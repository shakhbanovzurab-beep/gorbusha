"""Store product categories nest under a parent category (2026-12-16)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "5d38009ab535"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "store_product_categories"


def upgrade(scope: MigrationScope) -> None:
    """Add the parent of a category and materialize categories imported with products."""
    del scope
    op.add_column(TABLE, sa.Column("parent_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_store_product_categories_parent_id_store_product_categories"),
        TABLE,
        TABLE,
        ["parent_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_store_product_categories_org_parent"), TABLE, ["org_id", "parent_id"])
    op.create_check_constraint(
        op.f("ck_store_product_categories_no_self_parent"),
        TABLE,
        "parent_id IS NULL OR parent_id <> id",
    )
    # Категории, пришедшие только с товарами, получают строку, чтобы их можно было вложить.
    op.execute(
        sa.text(
            """
            INSERT INTO store_product_categories (id, org_id, name, created_at, updated_at)
            SELECT gen_random_uuid(), picked.org_id, picked.name, now(), now()
            FROM (
                SELECT DISTINCT ON (p.org_id, lower(btrim(p.category)))
                       p.org_id, left(btrim(p.category), 120) AS name
                FROM store_products p
                WHERE btrim(p.category) <> ''
                ORDER BY p.org_id, lower(btrim(p.category)), left(btrim(p.category), 120)
            ) picked
            WHERE NOT EXISTS (
                SELECT 1 FROM store_product_categories existing
                WHERE existing.org_id = picked.org_id
                  AND lower(existing.name) = lower(picked.name)
            )
            """
        )
    )


def downgrade(scope: MigrationScope) -> None:
    """Drop the parent link; categories stay stored as flat names."""
    del scope
    op.drop_constraint(op.f("ck_store_product_categories_no_self_parent"), TABLE, type_="check")
    op.drop_index(op.f("ix_store_product_categories_org_parent"), table_name=TABLE)
    op.drop_constraint(
        op.f("fk_store_product_categories_parent_id_store_product_categories"),
        TABLE,
        type_="foreignkey",
    )
    op.drop_column(TABLE, "parent_id")
