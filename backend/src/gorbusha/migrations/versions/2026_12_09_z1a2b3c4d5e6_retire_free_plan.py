"""Retire the Free plan from the product catalogue (ADR 0091).

The row stays as billing's internal fallback for lapsed subscriptions, but it is archived:
the pricing page stops offering it and the admin catalogue does not list it. No schema
changes; the fallback id remains stable for entitlements.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope, runs_in
from gorbusha.core.kernel.homes import Home

revision: str = "z1a2b3c4d5e6"
down_revision: str | None = "x8a9b0c1d2e3"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = (Home.EU,)

FREE_PLAN_ID = "0199f2a0-0000-7000-8000-000000000001"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Take the fallback plan off sale without deleting the row entitlements fall back to."""
    del scope
    op.execute(
        sa.text(
            "UPDATE tariffs SET archived_at = now(), is_active = false, is_featured = false "
            "WHERE id = CAST(:id AS uuid)"
        ).bindparams(id=FREE_PLAN_ID)
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Offer the fallback plan again, as the seed left it."""
    del scope
    op.execute(
        sa.text(
            "UPDATE tariffs SET archived_at = NULL, is_active = true, is_featured = false "
            "WHERE id = CAST(:id AS uuid)"
        ).bindparams(id=FREE_PLAN_ID)
    )
