"""Expose the supplier's per-country choice to the store market read."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    runs_in,
)

revision: str = "j3e4f5a6b7c8"
down_revision: str | None = "i2d3e4f5a6b7"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

CATALOG = """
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
    sp.delivery_days,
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

OFFERS = """
CREATE OR REPLACE VIEW public.market_offers AS
SELECT
    po.id AS offer_id,
    po.org_id AS supplier_id,
    po.product_id AS catalog_product_id,
    po.sale_price AS price,
    po.stock,
    po.sku,
    po.place_kind,
    po.place_code,
    po.place_emoji,
    po.uploaded_at,
    po.price_list_id
FROM public.product_offers po
JOIN public.organizations o ON o.id = po.org_id
WHERE o.status = 'active' AND o.state = 'active'
"""

CATALOG_WITHOUT = """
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
    sp.delivery_days,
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
    ) AS supplier_count
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
LEFT JOIN public.supplier_profiles sp ON sp.org_id = l.org_id
WHERE o.status = 'active' AND o.state = 'active'
"""

OFFERS_WITHOUT = """
CREATE OR REPLACE VIEW public.market_offers AS
SELECT
    po.id AS offer_id,
    po.org_id AS supplier_id,
    po.product_id AS catalog_product_id,
    po.sale_price AS price,
    po.stock,
    po.sku,
    po.place_kind,
    po.place_code,
    po.place_emoji,
    po.uploaded_at
FROM public.product_offers po
JOIN public.organizations o ON o.id = po.org_id
WHERE o.status = 'active' AND o.state = 'active'
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Let the store read the supplier's per-country choices without a private table."""
    del scope
    op.execute(sa.text(CATALOG))
    op.execute(sa.text(OFFERS))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the extra columns from the market views."""
    del scope
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_catalog"))
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_offers"))
    op.execute(sa.text(CATALOG_WITHOUT))
    op.execute(sa.text(OFFERS_WITHOUT))
