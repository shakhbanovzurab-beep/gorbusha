"""The product's colour in the market views (2026-12-12).

A store compares offers only of the identical product (ADR 0097): the same model, memory and
colour. The colour a supplier set or the import read is a column of `catalog_products`; both
market views now carry it, appended, so the views are replaced in place.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "abe7da85cae5"
down_revision: str | None = "cf6e17e3247f"
branch_labels: str | None = None
depends_on: str | None = None

FORMER_CATALOG = """
CREATE OR REPLACE VIEW public.market_catalog AS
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

FORMER_BULK = """
CREATE OR REPLACE VIEW public.market_catalog_bulk AS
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

COLORED = ("    p.country_preferences\nFROM", "    p.country_preferences,\n    p.color\nFROM")
CATALOG = FORMER_CATALOG.replace(*COLORED)
BULK = FORMER_BULK.replace(*COLORED)


def _grants(scope: MigrationScope) -> None:
    for role in (scope.application_role, SWEEPER_ROLE):
        # nosemgrep: avoid-sqlalchemy-text — имя роли даёт раннер миграций, не пользователь
        op.execute(sa.text(f"GRANT SELECT ON public.market_catalog TO {role}"))
        # nosemgrep: avoid-sqlalchemy-text — имя роли даёт раннер миграций, не пользователь
        op.execute(sa.text(f"GRANT SELECT ON public.market_catalog_bulk TO {role}"))


def upgrade(scope: MigrationScope) -> None:
    """Append the colour to both market views."""
    op.execute(sa.text(CATALOG))
    op.execute(sa.text(BULK))
    _grants(scope)


def downgrade(scope: MigrationScope) -> None:
    """Drop the views and build them without the colour."""
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_catalog_bulk"))
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_catalog"))
    op.execute(sa.text(FORMER_CATALOG))
    op.execute(sa.text(FORMER_BULK))
    _grants(scope)
