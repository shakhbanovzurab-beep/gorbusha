"""Suppliers' goods stand in the store's own categories (ADR 0128, 2026-12-24).

A supplier's tree of groups is kept beside its products and reaches the market as a hint. A
store's corrections and the model's answers about doubtful models live in two tables; the
place of every other good is computed at read time and is not stored. The running release
ignores the new columns, and the new last column of the view changes nothing it reads.
The key on the products in use is added unchecked; the next revisions check it and build
its index without stopping writes.
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

from gorbusha.core.db.database_roles import SWEEPER_ROLE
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

revision: str = "a3d7f1c9e5b2"
down_revision: str | None = "c8f4e2a0b5d7"
branch_labels: str | None = None
depends_on: str | None = None

GROUPS = "catalog_supplier_groups"
RULES = "store_supply_rules"
VERDICTS = "store_supply_verdicts"
SETTINGS = "store_supply_settings"
PRODUCTS = "catalog_products"

SUPPLY_HEAD = """
CREATE OR REPLACE VIEW public.market_supply AS
SELECT
    l.id AS listing_id,
    l.org_id AS supplier_id,
    o.name AS supplier_name,
    l.product_id,
    offer.sku,
    p.name,
    p.brand,
    p.category,
    p.storage,
    p.color,
    offer.place_code AS country,
    offer.sale_price AS price,
    GREATEST(0, LEAST(
        COALESCE(l.stock, 0) - l.reserved_stock,
        COALESCE(offer.stock, 0)
            - COALESCE((l.reserved_countries ->> COALESCE(offer.place_code, ''))::integer, 0)
            - CASE WHEN offer.place_code IS NOT DISTINCT FROM best.place_code
                THEN GREATEST(0, l.reserved_stock - named.held) ELSE 0 END
    )) AS available,
    offer.place_code IS NOT DISTINCT FROM best.place_code AS best
"""
SUPPLY_TAIL = """
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
JOIN public.product_offers best ON best.id = l.best_offer_id
CROSS JOIN LATERAL (
    SELECT COALESCE(sum(held.value::integer), 0) AS held
    FROM jsonb_each_text(l.reserved_countries) held
) named
CROSS JOIN LATERAL (
    SELECT DISTINCT ON (po.place_code)
        po.place_code,
        po.sale_price,
        po.sku,
        sum(po.stock) OVER (PARTITION BY po.place_code) AS stock
    FROM public.product_offers po
    WHERE po.org_id = l.org_id AND po.product_id = l.product_id
    ORDER BY
        po.place_code,
        COALESCE(po.price_list_id::text = p.country_preferences ->> po.place_code, false) DESC,
        COALESCE(po.stock, 0) > 0 DESC,
        po.sale_price,
        po.id
) offer
"""
SUPPLY_WHERE = "WHERE o.status = 'active' AND o.state = 'active' AND l.currency = 'RUB'"
WITH_GROUP = (
    f"{SUPPLY_HEAD}, g.path AS supplier_group {SUPPLY_TAIL}"
    f"LEFT JOIN public.{GROUPS} g ON g.id = p.supplier_group_id {SUPPLY_WHERE}"
)
WITHOUT_GROUP = f"{SUPPLY_HEAD} {SUPPLY_TAIL} {SUPPLY_WHERE}"


def upgrade(scope: MigrationScope) -> None:
    """Keep the suppliers' groups, the stores' corrections and the model's answers."""
    op.create_table(
        GROUPS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("path", ARRAY(sa.Text()), nullable=False),
        _moment("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{GROUPS}")),
        sa.CheckConstraint("source IN ('file', '1c')", name=op.f(f"ck_{GROUPS}_source_known")),
        sa.CheckConstraint(
            "length(external_id) BETWEEN 1 AND 200", name=op.f(f"ck_{GROUPS}_external_id_length")
        ),
        sa.CheckConstraint(
            "cardinality(path) BETWEEN 1 AND 12", name=op.f(f"ck_{GROUPS}_path_depth")
        ),
        sa.UniqueConstraint(
            "org_id", "source", "external_id", name="uq_catalog_supplier_groups_external"
        ),
    )
    _open(scope, GROUPS)
    op.add_column(PRODUCTS, sa.Column("supplier_group_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f(f"fk_{PRODUCTS}_supplier_group_id_{GROUPS}"),
        PRODUCTS, GROUPS, ["supplier_group_id"], ["id"], ondelete="SET NULL",
        postgresql_not_valid=True,
    )  # fmt: skip
    op.execute(sa.text(WITH_GROUP))
    op.add_column(SETTINGS, sa.Column("sorted_basis", sa.Text(), nullable=True))
    _create_answers(scope)


def _create_answers(scope: MigrationScope) -> None:
    op.create_table(
        RULES,
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        _moment("updated_at"),
        sa.PrimaryKeyConstraint("org_id", "subject", name=op.f(f"pk_{RULES}")),
        sa.CheckConstraint("subject ~ '^(model|line):'", name=op.f(f"ck_{RULES}_subject_shape")),
        _category_key(RULES),
    )
    op.create_table(
        VERDICTS,
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("basis", sa.Text(), nullable=False),
        _moment("decided_at"),
        sa.PrimaryKeyConstraint("org_id", "model", name=op.f(f"pk_{VERDICTS}")),
        _category_key(VERDICTS),
    )
    for table in (RULES, VERDICTS):
        op.create_index(f"ix_{table}_category_id", table, ["category_id"])
        _open(scope, table)


def _category_key(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["category_id"],
        ["store_product_categories.id"],
        name=op.f(f"fk_{table}_category_id_store_product_categories"),
        ondelete="CASCADE",
    )


def _moment(name: str) -> sa.Column[datetime]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _open(scope: MigrationScope, table: str) -> None:
    enable_company_isolation(table)
    grant_to_application(scope, table, APPLICATION_WRITES)
    grant_to_sweeper(table, ("SELECT",))


def downgrade(scope: MigrationScope) -> None:
    """Return the view without the group and drop what was added."""
    op.execute(sa.text("DROP VIEW public.market_supply"))
    op.execute(sa.text(WITHOUT_GROUP))
    for role in (scope.application_role, SWEEPER_ROLE):
        # nosemgrep: avoid-sqlalchemy-text — имя роли даёт раннер миграций, не пользователь
        op.execute(sa.text(f"GRANT SELECT ON public.market_supply TO {role}"))
    op.drop_column(SETTINGS, "sorted_basis")
    op.drop_column(PRODUCTS, "supplier_group_id")
    for table in (VERDICTS, RULES, GROUPS):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
        op.drop_table(table)
