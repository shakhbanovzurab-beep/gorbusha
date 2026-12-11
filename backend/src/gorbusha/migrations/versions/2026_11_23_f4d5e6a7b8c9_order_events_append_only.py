"""The order timeline is append-only for the application (G2.5)."""

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    MigrationScope,
    grant_to_application,
    revoke_from_application,
)

revision: str = "f4d5e6a7b8c9"
down_revision: str | None = "e3c4d5f6a7b8"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Let the application add and read events, never rewrite or erase them."""
    revoke_from_application(scope, "order_events")
    grant_to_application(scope, "order_events", ("SELECT", "INSERT"))


def downgrade(scope: MigrationScope) -> None:
    """Return the full write grant."""
    revoke_from_application(scope, "order_events")
    grant_to_application(scope, "order_events", APPLICATION_WRITES)
