"""A country of a supplier's product is a good of its own (ADR 0125, 2026-12-23).

`market_supply` gives one row per listing and country, at that country's price and stock; it
used to give only the country of the listing's best offer. A draft line, an order line and a
reservation name the country they were ordered from, and a listing counts what its orders hold
by country. NULL is an order that names no country, as every earlier one; an empty string is
the offers whose supplier named none.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "d8f2b6c4a1e7"
down_revision: str | None = "c5e1a9d7b3f8"
branch_labels: str | None = None
depends_on: str | None = None

LISTINGS = "market_listings"
# Таблица, её уникальность строки и столбцы этой уникальности без страны.
LINES = (
    (
        "order_draft_items",
        "uq_order_draft_items_line",
        ("draft_id", "supplier_org_id", "product_id"),
    ),
    ("order_reservations", "uq_order_reservations_order_product", ("order_id", "product_id")),
)
WITH_COUNTRY = ("order_draft_items", "order_items", "order_reservations")

# Предложение страны выбирается как в каталоге (`market_reads._best_offer`): прайс, который
# поставщик назначил стране, затем наличие, цена и id. Заказы без страны держат лучшую.
SUPPLY = """
CREATE OR REPLACE VIEW public.market_supply AS
SELECT
    l.id AS listing_id,
    l.org_id AS supplier_id,
    o.name AS supplier_name,
    l.product_id,
    offer.sku,
    p.name,
    p.brand,
    p.category,
    p.storage,
    p.color,
    offer.place_code AS country,
    offer.sale_price AS price,
    GREATEST(0, LEAST(
        COALESCE(l.stock, 0) - l.reserved_stock,
        COALESCE(offer.stock, 0)
            - COALESCE((l.reserved_countries ->> COALESCE(offer.place_code, ''))::integer, 0)
            - CASE WHEN offer.place_code IS NOT DISTINCT FROM best.place_code
                THEN GREATEST(0, l.reserved_stock - named.held) ELSE 0 END
    )) AS available,
    offer.place_code IS NOT DISTINCT FROM best.place_code AS best
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
JOIN public.product_offers best ON best.id = l.best_offer_id
CROSS JOIN LATERAL (
    SELECT COALESCE(sum(held.value::integer), 0) AS held
    FROM jsonb_each_text(l.reserved_countries) held
) named
CROSS JOIN LATERAL (
    SELECT DISTINCT ON (po.place_code)
        po.place_code,
        po.sale_price,
        po.sku,
        sum(po.stock) OVER (PARTITION BY po.place_code) AS stock
    FROM public.product_offers po
    WHERE po.org_id = l.org_id AND po.product_id = l.product_id
    ORDER BY
        po.place_code,
        COALESCE(po.price_list_id::text = p.country_preferences ->> po.place_code, false) DESC,
        COALESCE(po.stock, 0) > 0 DESC,
        po.sale_price,
        po.id
) offer
WHERE o.status = 'active' AND o.state = 'active' AND l.currency = 'RUB'
"""

BEFORE = """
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
    """Name the country in every line, count what is held by country, list each country."""
    del scope
    for table in WITH_COUNTRY:
        op.add_column(table, sa.Column("country", sa.Text(), nullable=True))
        op.create_check_constraint(
            op.f(f"ck_{table}_country_length"), table, "length(country) <= 2"
        )
    for table, name, columns in LINES:
        op.drop_constraint(name, table, type_="unique")
        op.create_unique_constraint(
            name, table, [*columns, "country"], postgresql_nulls_not_distinct=True
        )
    op.add_column(
        LISTINGS,
        sa.Column(
            "reserved_countries", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
    )
    op.create_check_constraint(
        op.f(f"ck_{LISTINGS}_reserved_countries_object"),
        LISTINGS,
        "jsonb_typeof(reserved_countries) = 'object'",
    )
    op.execute(sa.text(SUPPLY))


def downgrade(scope: MigrationScope) -> None:
    """Join the lines that differ by country only, forget the countries, restore the view."""
    op.execute(sa.text("DROP VIEW public.market_supply"))
    op.drop_constraint(op.f(f"ck_{LISTINGS}_reserved_countries_object"), LISTINGS, type_="check")
    op.drop_column(LISTINGS, "reserved_countries")
    for table, name, columns in LINES:
        op.drop_constraint(name, table, type_="unique")
        _join_countries(table, columns)
        op.create_unique_constraint(name, table, list(columns))
    for table in WITH_COUNTRY:
        op.drop_constraint(op.f(f"ck_{table}_country_length"), table, type_="check")
        op.drop_column(table, "country")
    op.execute(sa.text(BEFORE))
    for role in (scope.application_role, SWEEPER_ROLE):
        # nosemgrep: avoid-sqlalchemy-text — имя роли даёт раннер миграций, не пользователь
        op.execute(sa.text(f"GRANT SELECT ON public.market_supply TO {role}"))


def _join_countries(table: str, columns: tuple[str, ...]) -> None:
    """One line per product with the units of all its countries."""
    line = ", ".join(columns)
    whole = (
        "SELECT min(id::text)::uuid AS id, sum(quantity) AS units "  # noqa: S608  # nosec B608 — имена таблиц и столбцов — константы файла
        f"FROM public.{table} GROUP BY {line}"
    )
    op.execute(
        # nosemgrep: avoid-sqlalchemy-text — имена таблиц и столбцов — константы файла
        sa.text(
            f"UPDATE public.{table} t SET quantity = LEAST(9999, w.units) "  # noqa: S608  # nosec B608 — то же
            f"FROM ({whole}) w WHERE w.id = t.id AND w.units <> t.quantity"
        )
    )
    op.execute(
        # nosemgrep: avoid-sqlalchemy-text — то же: имена — константы файла
        sa.text(f"DELETE FROM public.{table} WHERE id NOT IN (SELECT id FROM ({whole}) w)")  # noqa: S608  # nosec B608 — то же
    )
