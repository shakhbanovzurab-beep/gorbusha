"""A products view for the SQL console, safe under row-level security (G1.6).

The console can query the catalogue tables directly. This view keeps the old
`products` shortcut and runs as its invoker, so the base tables' company isolation
still hides every other account's rows.
"""

from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    grant_to_application,
    revoke_from_application,
    runs_in,
)

revision: str = "f3a4b5c6d7e8"
down_revision: str | None = "b1c2d3e4f5a6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

PRODUCTS_VIEW = """
CREATE VIEW products WITH (security_invoker = true, security_barrier = true) AS
SELECT
    p.name,
    p.brand,
    p.category,
    l.purchase_price AS best_price,
    v.name AS best_supplier,
    o.place_code AS country,
    (
        SELECT count(*)
        FROM product_offers counted
        WHERE counted.org_id = p.org_id AND counted.product_id = p.id
    ) AS offers_count,
    l.stock,
    (l.sale_price - l.purchase_price) / NULLIF(l.purchase_price, 0) * 100 AS markup,
    l.sale_price,
    l.sale_price - l.purchase_price AS margin,
    l.updated_at
FROM catalog_products p
JOIN market_listings l ON l.product_id = p.id
JOIN product_offers o ON o.id = l.best_offer_id
JOIN vendors v ON v.id = o.vendor_id
"""


@runs_in(EVERY_HOME)
def upgrade(scope: MigrationScope) -> None:
    """Create the view and let the application read it."""
    op.execute(PRODUCTS_VIEW)
    grant_to_application(scope, "products", ("SELECT",))


@runs_in(EVERY_HOME)
def downgrade(scope: MigrationScope) -> None:
    """Drop the view and its grant."""
    revoke_from_application(scope, "products")
    op.execute("DROP VIEW IF EXISTS products")
