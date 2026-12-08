"""The supplier's contact card and the retired specialization and delivery fields (2026-12-08)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "w7f8a9b0c1d2"
down_revision: str | None = "v6e7f8a9b0c1"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

CATALOG = """
CREATE VIEW public.market_catalog AS
SELECT
    l.id AS listing_id,
    l.product_id AS catalog_product_id,
    p.key AS product_key,
    p.name,
    p.brand,
    p.storage,
    p.category,
    l.sale_price,
    l.stock,
    l.currency,
    l.sku,
    l.updated_at,
    l.org_id AS supplier_id,
    o.name AS supplier_name,
    o.city AS supplier_city,
    o.status AS supplier_status,
    sp.rating AS supplier_rating,
    o.contact_name AS supplier_contact_name,
    o.phone AS supplier_phone,
    COALESCE(sp.telegram_username, '') AS supplier_telegram_username,
    sp.min_order,
    (
        SELECT count(*)
        FROM public.product_offers po
        WHERE po.org_id = l.org_id AND po.product_id = l.product_id
    ) AS offers_count,
    (
        SELECT count(DISTINCT l2.org_id)
        FROM public.market_listings l2
        JOIN public.catalog_products p2 ON p2.id = l2.product_id
        JOIN public.organizations o2 ON o2.id = l2.org_id
        WHERE p2.key = p.key AND o2.status = 'active' AND o2.state = 'active'
    ) AS supplier_count,
    p.country_preferences
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
LEFT JOIN public.supplier_profiles sp ON sp.org_id = l.org_id
WHERE o.status = 'active' AND o.state = 'active'
"""

BULK = """
CREATE VIEW public.market_catalog_bulk AS
SELECT
    l.id AS listing_id,
    l.product_id AS catalog_product_id,
    p.key AS product_key,
    p.name,
    p.brand,
    p.storage,
    p.category,
    l.sale_price,
    l.stock,
    l.currency,
    l.sku,
    l.updated_at,
    l.org_id AS supplier_id,
    o.name AS supplier_name,
    o.city AS supplier_city,
    o.status AS supplier_status,
    sp.rating AS supplier_rating,
    o.contact_name AS supplier_contact_name,
    o.phone AS supplier_phone,
    COALESCE(sp.telegram_username, '') AS supplier_telegram_username,
    sp.min_order,
    p.country_preferences
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
LEFT JOIN public.supplier_profiles sp ON sp.org_id = l.org_id
WHERE o.status = 'active' AND o.state = 'active'
"""

FORMER_CATALOG = CATALOG.replace(
    "    o.contact_name AS supplier_contact_name,\n"
    "    o.phone AS supplier_phone,\n"
    "    COALESCE(sp.telegram_username, '') AS supplier_telegram_username,\n"
    "    sp.min_order,\n",
    "    sp.delivery_days,\n    sp.min_order,\n",
)
FORMER_BULK = BULK.replace(
    "    o.contact_name AS supplier_contact_name,\n"
    "    o.phone AS supplier_phone,\n"
    "    COALESCE(sp.telegram_username, '') AS supplier_telegram_username,\n"
    "    sp.min_order,\n",
    "    sp.delivery_days,\n    sp.min_order,\n",
)


def _views() -> None:
    """Drop both market views; the new columns change their shape."""
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_catalog_bulk"))
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_catalog"))


def _grants(scope: MigrationScope) -> None:
    for role in (scope.application_role, SWEEPER_ROLE):
        op.execute(sa.text(f"GRANT SELECT ON public.market_catalog TO {role}"))
        op.execute(sa.text(f"GRANT SELECT ON public.market_catalog_bulk TO {role}"))


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Store the supplier's Telegram and expose its contacts instead of delivery terms."""
    _views()
    op.add_column(
        "supplier_profiles",
        sa.Column("telegram_username", sa.Text(), server_default="", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_supplier_profiles_telegram_length"),
        "supplier_profiles",
        "length(telegram_username) <= 64",
    )
    op.drop_constraint(
        op.f("ck_supplier_profiles_specialization"), "supplier_profiles", type_="check"
    )
    op.drop_constraint(
        op.f("ck_supplier_profiles_delivery_days"), "supplier_profiles", type_="check"
    )
    op.drop_column("supplier_profiles", "specialization")
    op.drop_column("supplier_profiles", "delivery_days")
    op.execute(sa.text(CATALOG))
    op.execute(sa.text(BULK))
    _grants(scope)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Bring back the old supplier profile and market shape."""
    _views()
    op.drop_constraint(
        op.f("ck_supplier_profiles_telegram_length"), "supplier_profiles", type_="check"
    )
    op.drop_column("supplier_profiles", "telegram_username")
    op.add_column(
        "supplier_profiles",
        sa.Column("specialization", sa.Text(), server_default="", nullable=False),
    )
    op.add_column(
        "supplier_profiles",
        sa.Column("delivery_days", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_supplier_profiles_specialization"),
        "supplier_profiles",
        "length(specialization) <= 120",
    )
    op.create_check_constraint(
        op.f("ck_supplier_profiles_delivery_days"),
        "supplier_profiles",
        "delivery_days BETWEEN 0 AND 365",
    )
    op.execute(sa.text(FORMER_CATALOG))
    op.execute(sa.text(FORMER_BULK))
    _grants(scope)
