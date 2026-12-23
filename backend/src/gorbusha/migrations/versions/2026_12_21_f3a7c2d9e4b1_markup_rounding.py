"""Round sale prices of percentage markups up to fifty roubles (ADR 0108)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "f3a7c2d9e4b1"
down_revision: str | None = "9e8d7c6b5a4f"
branch_labels: str | None = None
depends_on: str | None = None

CHOSEN = """
WITH chosen AS (
    SELECT
        po.id,
        po.price,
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
SET sale_price = GREATEST(0, %s)
FROM chosen c
WHERE c.id = po.id
"""

LISTINGS = """
UPDATE public.market_listings l
SET sale_price = po.sale_price
FROM public.product_offers po
WHERE po.id = l.best_offer_id
"""

UPGRADE_FORMULA = """CASE
    WHEN c.kind = 'percent' AND c.value > 0
        THEN CEIL(c.price * (1 + c.value / 100) / 50) * 50
    WHEN c.kind = 'percent'
        THEN ROUND(c.price, 0)
    ELSE ROUND(c.price + c.value, 0)
END"""

DOWNGRADE_FORMULA = """CASE
    WHEN c.kind = 'percent'
        THEN c.price * (1 + c.value / 100)
    ELSE c.price + c.value
END"""


def upgrade(scope: MigrationScope) -> None:
    """Recompute derived offer and listing sale prices with the new rounding."""
    del scope
    # nosemgrep: avoid-sqlalchemy-text — текст собран из констант этой ревизии
    op.execute(sa.text(CHOSEN % UPGRADE_FORMULA))
    op.execute(sa.text(LISTINGS))


def downgrade(scope: MigrationScope) -> None:
    """Restore derived offer and listing sale prices rounded half up to whole roubles."""
    del scope
    # nosemgrep: avoid-sqlalchemy-text — текст собран из констант этой ревизии
    op.execute(sa.text(CHOSEN % (f"ROUND({DOWNGRADE_FORMULA}, 0)")))
    op.execute(sa.text(LISTINGS))
