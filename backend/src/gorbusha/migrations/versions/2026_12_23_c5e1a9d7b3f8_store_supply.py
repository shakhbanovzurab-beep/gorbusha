"""On-demand sales: the suppliers' goods in a store's own showcase (ADR 0125, 2026-12-23).

`market_supply` is what a store can order now: one row per listing of an active supplier, at
the listing's price, with the country of the offer that price comes from and the units left of
that country. The store's own choices live in three tables: the switch and the scope of the
broadcast, the decisions about single goods, and which good every ordered product was.
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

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

revision: str = "c5e1a9d7b3f8"
down_revision: str | None = "f3b8d2a6c4e7"
branch_labels: str | None = None
depends_on: str | None = None

SETTINGS = "store_supply_settings"
GOODS = "store_supply_goods"
LINKS = "store_supply_links"
KEY_CHECK = "sku ~ '^GB-[0-9A-F]{12}$'"

SUPPLY = """
CREATE VIEW public.market_supply AS
SELECT
    l.id AS listing_id,
    l.org_id AS supplier_id,
    o.name AS supplier_name,
    l.product_id,
    l.sku,
    p.name,
    p.brand,
    p.category,
    p.storage,
    p.color,
    best.place_code AS country,
    l.sale_price AS price,
    GREATEST(0, LEAST(COALESCE(l.stock, 0), COALESCE(same.stock, 0)) - l.reserved_stock)
        AS available
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
JOIN public.product_offers best ON best.id = l.best_offer_id
CROSS JOIN LATERAL (
    SELECT sum(po.stock) AS stock
    FROM public.product_offers po
    WHERE po.org_id = l.org_id
      AND po.product_id = l.product_id
      AND po.place_code IS NOT DISTINCT FROM best.place_code
) same
WHERE o.status = 'active' AND o.state = 'active' AND l.currency = 'RUB'
"""


def upgrade(scope: MigrationScope) -> None:
    """Create the view of the suppliers' goods and the store's choices about them."""
    op.execute(sa.text(SUPPLY))
    for role in (scope.application_role, SWEEPER_ROLE):
        # nosemgrep: avoid-sqlalchemy-text — имя роли даёт раннер миграций, не пользователь
        op.execute(sa.text(f"GRANT SELECT ON public.market_supply TO {role}"))
    _create_settings(scope)
    _create_goods(scope)
    _create_links(scope)


def _create_settings(scope: MigrationScope) -> None:
    op.create_table(
        SETTINGS,
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("scope", sa.Text(), server_default="all", nullable=False),
        sa.Column("suppliers_off", JSONB(), server_default="[]", nullable=False),
        sa.Column("categories", JSONB(), server_default="{}", nullable=False),
        _moment("updated_at"),
        sa.PrimaryKeyConstraint("org_id", name=op.f(f"pk_{SETTINGS}")),
        sa.CheckConstraint("scope IN ('all', 'selected')", name=op.f(f"ck_{SETTINGS}_scope_known")),
        sa.CheckConstraint(
            "jsonb_typeof(suppliers_off) = 'array'", name=op.f(f"ck_{SETTINGS}_suppliers_array")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(categories) = 'object'", name=op.f(f"ck_{SETTINGS}_categories_object")
        ),
    )
    _open(scope, SETTINGS)


def _create_goods(scope: MigrationScope) -> None:
    op.create_table(
        GOODS,
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.Text(), nullable=False),
        sa.Column("included", sa.Boolean(), nullable=True),
        sa.Column("supplier_id", sa.Uuid(), nullable=True),
        sa.Column("markup_kind", sa.Text(), nullable=True),
        sa.Column("markup_value", sa.Numeric(14, 2), nullable=True),
        sa.Column("retail_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("settled", sa.Integer(), server_default="0", nullable=False),
        _moment("updated_at"),
        sa.PrimaryKeyConstraint("org_id", "sku", name=op.f(f"pk_{GOODS}")),
        sa.CheckConstraint(KEY_CHECK, name=op.f(f"ck_{GOODS}_sku_shape")),
        sa.CheckConstraint(
            "markup_kind IS NULL OR markup_kind IN ('percent', 'fixed')",
            name=op.f(f"ck_{GOODS}_markup_known"),
        ),
        sa.CheckConstraint(
            "(markup_kind IS NULL) = (markup_value IS NULL)", name=op.f(f"ck_{GOODS}_markup_whole")
        ),
        sa.CheckConstraint(
            "markup_value IS NULL OR markup_value >= 0",
            name=op.f(f"ck_{GOODS}_markup_not_negative"),
        ),
        sa.CheckConstraint(
            "retail_price IS NULL OR retail_price >= 0",
            name=op.f(f"ck_{GOODS}_retail_not_negative"),
        ),
        sa.CheckConstraint(
            "retail_price IS NULL OR markup_kind IS NULL", name=op.f(f"ck_{GOODS}_one_price_rule")
        ),
        sa.CheckConstraint(
            "category IS NULL OR length(category) <= 120", name=op.f(f"ck_{GOODS}_category_length")
        ),
    )
    _open(scope, GOODS)


def _create_links(scope: MigrationScope) -> None:
    op.create_table(
        LINKS,
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.Text(), nullable=False),
        _moment("linked_at"),
        sa.PrimaryKeyConstraint("org_id", "product_id", name=op.f(f"pk_{LINKS}")),
        sa.CheckConstraint(KEY_CHECK, name=op.f(f"ck_{LINKS}_sku_shape")),
    )
    _open(scope, LINKS)


def _moment(name: str) -> sa.Column[datetime]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _open(scope: MigrationScope, table: str) -> None:
    enable_company_isolation(table)
    grant_to_application(scope, table, APPLICATION_WRITES)
    grant_to_sweeper(table, ("SELECT",))


def downgrade(scope: MigrationScope) -> None:
    """Drop the store's choices and the view."""
    for table in (LINKS, GOODS, SETTINGS):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
        op.drop_table(table)
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_supply"))
