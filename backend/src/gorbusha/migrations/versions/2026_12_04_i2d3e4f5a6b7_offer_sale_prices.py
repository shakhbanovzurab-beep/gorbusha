"""Keep every offer's sale price beside its purchase price (the store market)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    runs_in,
)

revision: str = "i2d3e4f5a6b7"
down_revision: str | None = "h1c2d3e4f5a6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

BACKFILL = """
WITH chosen AS (
    SELECT
        po.id,
        COALESCE(o.kind, pr.kind, cr.kind, vr.kind, ar.kind, 'percent') AS kind,
        COALESCE(o.value, pr.value, cr.value, vr.value, ar.value, 0) AS value
    FROM public.product_offers po
    JOIN public.catalog_products p ON p.id = po.product_id AND p.org_id = po.org_id
    LEFT JOIN public.markup_overrides o
        ON o.org_id = po.org_id AND o.product_id = po.product_id
    LEFT JOIN LATERAL (
        SELECT r.kind, r.value
        FROM public.markup_rules r
        WHERE r.org_id = po.org_id AND r.active
          AND r.scope = 'product' AND r.target = p.key
        ORDER BY r.priority DESC
        LIMIT 1
    ) pr ON true
    LEFT JOIN LATERAL (
        SELECT r.kind, r.value
        FROM public.markup_rules r
        WHERE r.org_id = po.org_id AND r.active
          AND r.scope = 'category' AND r.target = p.category
        ORDER BY r.priority DESC
        LIMIT 1
    ) cr ON true
    LEFT JOIN LATERAL (
        SELECT r.kind, r.value
        FROM public.markup_rules r
        WHERE r.org_id = po.org_id AND r.active
          AND r.scope = 'vendor' AND r.target = po.vendor_id::text
        ORDER BY r.priority DESC
        LIMIT 1
    ) vr ON true
    LEFT JOIN LATERAL (
        SELECT r.kind, r.value
        FROM public.markup_rules r
        WHERE r.org_id = po.org_id AND r.active
          AND r.scope = 'all' AND r.target = 'all'
        ORDER BY r.priority DESC
        LIMIT 1
    ) ar ON true
)
UPDATE public.product_offers po
SET sale_price = ROUND(GREATEST(
    0,
    CASE WHEN c.kind = 'percent'
         THEN po.price * (1 + c.value / 100)
         ELSE po.price + c.value
    END
), 0)
FROM chosen c
WHERE c.id = po.id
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
    po.uploaded_at
FROM public.product_offers po
JOIN public.organizations o ON o.id = po.org_id
WHERE o.status = 'active' AND o.state = 'active'
"""

PURCHASE = """
CREATE OR REPLACE VIEW public.market_offers AS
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


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the sale price, fill it from the rules and show it in the store's offers view."""
    del scope
    op.add_column(
        "product_offers",
        sa.Column("sale_price", sa.Numeric(14, 2), server_default="0", nullable=False),
    )
    op.execute(sa.text(BACKFILL))
    op.execute(sa.text(OFFERS))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Show the purchase price in the store's offers view and drop the sale price."""
    del scope
    op.execute(sa.text(PURCHASE))
    op.drop_column("product_offers", "sale_price")
