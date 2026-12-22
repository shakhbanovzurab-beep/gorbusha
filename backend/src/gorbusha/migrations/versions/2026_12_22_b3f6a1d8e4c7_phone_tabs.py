"""The phone's bottom bar in Settings > Appearance (ADR 0109, 2026-12-22).

`user_appearance` gains one ordered list of sections per panel: the supplier's cabinet, the
store's and the admin panel. A person who chose nothing gets the standard five. This
only adds columns with defaults: the running release ignores them.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "b3f6a1d8e4c7"
down_revision: str | None = "a7d3e9b1c5f4"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "user_appearance"
TOOLS = "'meetings', 'mail', 'calendar', 'kanban', 'whiteboards', 'file-manager'"
SUPPLIER = f"'dashboard', 'products', 'stores', 'orders', 'messages', {TOOLS}"
STORE = (
    f"'dashboard', 'products', 'orders', 'my-products', 'sales', 'suppliers', 'messages', {TOOLS}"
)
ADMIN = "'dashboard', 'users', 'plans', 'ai-models', 'livekit', 'support', 'complaints'"
# Столбец, его разделы и панель по умолчанию на момент ревизии.
BARS = (
    ("supplier_phone_tabs", SUPPLIER, "{dashboard,products,stores,orders,messages}"),
    ("store_phone_tabs", STORE, "{dashboard,products,orders,sales,messages}"),
    ("admin_phone_tabs", ADMIN, "{dashboard,users,ai-models,support,complaints}"),
)


def upgrade(scope: MigrationScope) -> None:
    """Add the three bars and their constraints."""
    del scope
    for column, sections, default in BARS:
        op.add_column(
            TABLE,
            sa.Column(column, sa.ARRAY(sa.Text()), server_default=default, nullable=False),
        )
        op.create_check_constraint(
            op.f(f"ck_{TABLE}_{column}_known"),
            TABLE,
            f"{column} <@ ARRAY[{sections}]::text[] AND cardinality({column}) BETWEEN 1 AND 5",
        )


def downgrade(scope: MigrationScope) -> None:
    """Drop the bars; their constraints go with them."""
    del scope
    for column, _, _ in reversed(BARS):
        op.drop_column(TABLE, column)
