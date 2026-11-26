"""The chosen offer is a price list and its place, so a reimport keeps the choice (owner's rule).

A vendor's price list may hold the same product twice for different countries; choosing only
the list cannot tell them apart. The choice therefore names the list and the offer's place
(`country:KZ`, `category:📱`, `none`), both of which survive the next import: offers are
recreated, their place is not.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "a5b6c7d8e9f0"
down_revision: str | tuple[str, str] | None = "f4a5b6c7d8e9"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Remember the place of the offer whose price list a product shows."""
    del scope
    op.add_column("catalog_products", sa.Column("preferred_place", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_catalog_products_preferred_place_length"),
        "catalog_products",
        "preferred_place IS NULL OR length(preferred_place) <= 80",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Forget the place; the list alone answers again."""
    del scope
    op.drop_constraint(
        op.f("ck_catalog_products_preferred_place_length"), "catalog_products", type_="check"
    )
    op.drop_column("catalog_products", "preferred_place")
