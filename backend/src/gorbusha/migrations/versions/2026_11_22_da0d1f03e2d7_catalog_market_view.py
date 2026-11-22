"""The cross-account market view: sale price and supplier profile only (G1.5).

A store cannot read `market_listings` directly: that row still holds the supplier's purchase
price and the route's account predicate would hide every other account. The view is owned by
the migration role (and is not `security_invoker`), so it reads all suppliers while exposing
only the fields a store may see: product identity, sale price, stock, SKU, supplier profile
and the counters. Purchase price, markup and upstream vendor stay out of the view.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "da0d1f03e2d7"
down_revision: str | None = "bcb26b4b0ac8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

OFFERS = """
CREATE VIEW public.market_offers AS
SELECT
    po.id AS offer_id,
    po.org_id AS supplier_id,
    po.product_id AS catalog_product_id,
    po.price,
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

VIEW = """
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


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the safe market projection and open it to stores and the sweeper."""
    op.execute(sa.text(VIEW))
    op.execute(sa.text(OFFERS))
    for view in ("market_catalog", "market_offers"):
        op.execute(sa.text(f"GRANT SELECT ON public.{view} TO {scope.application_role}"))
        op.execute(sa.text(f"GRANT SELECT ON public.{view} TO {SWEEPER_ROLE}"))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the projection."""
    del scope
    op.execute(sa.text("DROP VIEW public.market_offers"))
    op.execute(sa.text("DROP VIEW public.market_catalog"))
