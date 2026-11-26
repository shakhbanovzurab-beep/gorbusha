"""Store the source of a parsed price list's offer (G1.2).

The three imported workbooks differ in what an offer carries. The price list has a SKU, a
date, a country and a quantity. The pre-order list has a date, a country and a price. The
stock list has a country, a price and no quantity. The catalogue already keeps the product
and the offer; these columns keep the part that was lost on import — the printed date, the
currency, whether the stock list said the item is available, and where in the workbook the
row was read from.
"""

from typing import Any

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "a9b8c7d6e5f4"
down_revision: str | None = "e2f3a4b5c6d7"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


def moment(name: str, *, default_now: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=False,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Keep the product's colour and the offer's source in the catalogue."""
    del scope
    op.add_column("catalog_products", sa.Column("color", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_catalog_products_color_length",
        "catalog_products",
        "color IS NULL OR length(color) <= 60",
    )
    op.add_column(
        "product_offers",
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
    )
    op.add_column("product_offers", sa.Column("price_date", sa.Date(), nullable=True))
    op.add_column("product_offers", sa.Column("in_stock", sa.Boolean(), nullable=True))
    op.add_column("product_offers", sa.Column("source_sheet", sa.Text(), nullable=True))
    op.add_column("product_offers", sa.Column("source_row", sa.Integer(), nullable=True))
    op.add_column("product_offers", sa.Column("raw_line", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_product_offers_currency_length", "product_offers", "length(currency) = 3"
    )
    op.create_check_constraint(
        "ck_product_offers_source_sheet_length",
        "product_offers",
        "source_sheet IS NULL OR length(source_sheet) <= 120",
    )
    op.create_check_constraint(
        "ck_product_offers_source_row_positive",
        "product_offers",
        "source_row IS NULL OR source_row > 0",
    )
    op.create_check_constraint(
        "ck_product_offers_raw_line_length",
        "product_offers",
        "raw_line IS NULL OR length(raw_line) <= 2000",
    )
    op.create_index(
        "ix_product_offers_org_price_date",
        "product_offers",
        ["org_id", "price_date"],
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the source columns; the catalogue keeps its products and offers."""
    del scope
    op.drop_index("ix_product_offers_org_price_date", table_name="product_offers")
    op.drop_constraint("ck_product_offers_raw_line_length", "product_offers", type_="check")
    op.drop_constraint("ck_product_offers_source_row_positive", "product_offers", type_="check")
    op.drop_constraint("ck_product_offers_source_sheet_length", "product_offers", type_="check")
    op.drop_constraint("ck_product_offers_currency_length", "product_offers", type_="check")
    op.drop_column("product_offers", "raw_line")
    op.drop_column("product_offers", "source_row")
    op.drop_column("product_offers", "source_sheet")
    op.drop_column("product_offers", "in_stock")
    op.drop_column("product_offers", "price_date")
    op.drop_column("product_offers", "currency")
    op.drop_constraint("ck_catalog_products_color_length", "catalog_products", type_="check")
    op.drop_column("catalog_products", "color")
