"""A supplier picks which offer the stores see when price lists overlap (owner's rule).

The same product may come from several imported price lists with different prices. By
default the cheapest offer is shown. When the supplier chooses a price list for a product,
the market listing is rebuilt from that list's offer instead — and keeps working after the
next import, because the choice names the price list, not the offer row.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "f4a5b6c7d8e9"
down_revision: str | tuple[str, str] | None = "e3f4a5b6c7d8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Remember the price list whose offer a product shows to the stores."""
    del scope
    op.add_column(
        "catalog_products",
        sa.Column("preferred_price_list_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_catalog_products_preferred_price_list_id_price_lists"),
        "catalog_products",
        "price_lists",
        ["preferred_price_list_id"],
        ["id"],
        ondelete="SET NULL",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Forget the choice; the cheapest offer answers again."""
    del scope
    op.drop_constraint(
        op.f("fk_catalog_products_preferred_price_list_id_price_lists"),
        "catalog_products",
        type_="foreignkey",
    )
    op.drop_column("catalog_products", "preferred_price_list_id")
