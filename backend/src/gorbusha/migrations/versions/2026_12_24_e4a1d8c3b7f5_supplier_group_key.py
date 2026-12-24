"""The products' key to a supplier's group is checked (ADR 0126, ADR 0128).

The revision before added it unchecked; the check reads the products without stopping their
writes.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "e4a1d8c3b7f5"
down_revision: str | None = "a3d7f1c9e5b2"
branch_labels: str | None = None
depends_on: str | None = None

VALIDATE_KEY = """
ALTER TABLE public.catalog_products
VALIDATE CONSTRAINT fk_catalog_products_supplier_group_id_catalog_supplier_groups
"""


def upgrade(scope: MigrationScope) -> None:
    """Check every product's key."""
    del scope
    op.execute(sa.text(VALIDATE_KEY))


def downgrade(scope: MigrationScope) -> None:
    """Nothing to undo: the key goes with its column in the revision before."""
    del scope
