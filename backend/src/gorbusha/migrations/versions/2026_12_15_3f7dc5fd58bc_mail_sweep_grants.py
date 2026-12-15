"""Let the sweep role read mailboxes and Leo's readings.

ADR 0100. The mailbox watcher finds the plane's ready mailboxes and the readings sweep finds
readings left pending, both across every company, so both read under the sweep role. Neither
table was opened to it, and both reads failed in production.
"""

from typing import Final

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    grant_to_sweeper,
    revoke_from_sweeper,
)

revision: str = "3f7dc5fd58bc"
down_revision: str | None = "8c3d5e7f9a1b"
branch_labels: str | None = None
depends_on: str | None = None

TABLES: Final = ("mailboxes", "mail_readings")


def upgrade(scope: MigrationScope) -> None:
    """Grant the sweep role SELECT on the two tables."""
    del scope
    for table in TABLES:
        grant_to_sweeper(table, ("SELECT",))


def downgrade(scope: MigrationScope) -> None:
    """Revoke the sweep role's grants again."""
    del scope
    for table in TABLES:
        revoke_from_sweeper(table)
