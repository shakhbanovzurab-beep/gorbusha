"""A market view without the two per-row counts, for the bulk snapshot read.

`market_catalog` counts offers and suppliers with correlated subqueries because a page
shows those numbers on every row. A bulk read counts them once for the whole catalogue,
so it needs the same rows without the per-row work.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "m6b7c8d9e0f1"
down_revision: str | None = "l5a6b7c8d9e0"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

MARKET_BULK = """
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
    sp.delivery_days,
    sp.min_order,
    p.country_preferences
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
LEFT JOIN public.supplier_profiles sp ON sp.org_id = l.org_id
WHERE o.status = 'active' AND o.state = 'active'
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the count-free market view the bulk read selects from."""
    op.execute(sa.text(MARKET_BULK))
    for role in (scope.application_role, SWEEPER_ROLE):
        op.execute(sa.text(f"GRANT SELECT ON public.market_catalog_bulk TO {role}"))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the bulk-only view; the page view is untouched."""
    del scope
    op.execute(sa.text("DROP VIEW IF EXISTS public.market_catalog_bulk"))
