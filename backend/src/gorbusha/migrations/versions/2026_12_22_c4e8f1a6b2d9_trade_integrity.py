"""Repair what the old order and matching code left behind (platform audit, 2026-12-22).

Four defects are fixed in the code of the same release; this revision repairs their traces:

- a delivery lowered a listing's stock and left the offers it is summed from as they were, so
  the next rebuild would put the delivered units back on sale;
- a send cut midway kept stock reserved for orders that were never written, and a removed
  listing forgot the stock its orders still held;
- the same send left its draft in `sending`, where nobody could open or send it;
- names of different products were joined, and the aliases remember the wrong product.

Every step is idempotent. Nothing here can be undone: the wrong values are not kept.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "c4e8f1a6b2d9"
down_revision: str | None = "b3f6a1d8e4c7"
branch_labels: str | None = None
depends_on: str | None = None

# Лишние единицы снимаются в том же порядке, что при доставке: лучшее предложение, затем дешёвые.
OFFER_STOCK = """
WITH offers AS (
    SELECT o.id, o.stock, l.stock AS listed,
           sum(o.stock) OVER whole AS total,
           coalesce(sum(o.stock) OVER earlier, 0) AS before
    FROM public.product_offers o
    JOIN public.market_listings l ON l.org_id = o.org_id AND l.product_id = o.product_id
    WHERE o.stock > 0 AND l.stock IS NOT NULL
    WINDOW whole AS (PARTITION BY o.org_id, o.product_id),
           earlier AS (
               PARTITION BY o.org_id, o.product_id
               ORDER BY (o.id = l.best_offer_id) DESC, o.price, o.id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           )
)
UPDATE public.product_offers o
SET stock = f.stock - least(f.stock, greatest(0, f.total - f.listed - f.before))
FROM offers f
WHERE f.id = o.id AND f.total > f.listed AND f.total - f.listed > f.before
"""

RESERVED_STOCK = """
UPDATE public.market_listings l
SET reserved_stock = h.held
FROM (
    SELECT m.id, coalesce(sum(r.quantity), 0) AS held
    FROM public.market_listings m
    LEFT JOIN public.order_reservations r
        ON r.supplier_org_id = m.org_id AND r.product_id = m.product_id AND r.state = 'held'
    GROUP BY m.id
) h
WHERE h.id = l.id AND l.reserved_stock <> h.held
"""

STUCK_DRAFTS = """
UPDATE public.order_drafts d
SET status = 'open', updated_at = now()
FROM (
    SELECT DISTINCT ON (s.org_id) s.id
    FROM public.order_drafts s
    WHERE s.status = 'sending' AND s.updated_at < now() - interval '10 minutes'
      AND NOT EXISTS (
          SELECT FROM public.order_drafts o WHERE o.org_id = s.org_id AND o.status = 'open'
      )
    ORDER BY s.org_id, s.updated_at DESC
) latest
WHERE latest.id = d.id
"""

# Псевдоним — кэш сопоставления: следующий импорт построит его заново по новым правилам.
GUESSED_ALIASES = """
DELETE FROM public.catalog_product_aliases WHERE method IN ('fuzzy', 'sku')
"""


def upgrade(scope: MigrationScope) -> None:
    """Bring offers, reservations, drafts and aliases to what the orders say."""
    del scope
    for statement in (OFFER_STOCK, RESERVED_STOCK, STUCK_DRAFTS, GUESSED_ALIASES):
        op.execute(sa.text(statement))


def downgrade(scope: MigrationScope) -> None:
    """Nothing to restore: the previous revision reads the repaired rows as they are."""
    del scope
