"""Leo makes reversible changes itself (ADR 0098 LO-D1, 2026-12-14).

An action Leo carried out without a card is `approved_via = 'auto'`: its approval is the
person's standing choice in Settings > Leo, `agent_settings.autonomy`, on by default. Rolling
back keeps such actions as approved on the screen, the channel closest to them, before the
narrower check returns, and drops the switch: every write asks again.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "254ed64cb1fd"
down_revision: str | None = "abe7da85cae5"
branch_labels: str | None = None
depends_on: str | None = None

CHECK = "ck_agent_actions_via_known"


def upgrade(scope: MigrationScope) -> None:
    """Allow the automatic approval and add the person's switch, on by default."""
    del scope
    op.drop_constraint(op.f(CHECK), "agent_actions", type_="check")
    op.create_check_constraint(
        op.f(CHECK),
        "agent_actions",
        "approved_via IS NULL OR approved_via IN ('web', 'inbox', 'voice', 'auto')",
    )
    op.add_column(
        "agent_settings",
        sa.Column("autonomy", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade(scope: MigrationScope) -> None:
    """Automatic approvals become screen ones; the switch goes."""
    del scope
    op.drop_column("agent_settings", "autonomy")
    op.drop_constraint(op.f(CHECK), "agent_actions", type_="check")
    op.execute("UPDATE agent_actions SET approved_via = 'web' WHERE approved_via = 'auto'")
    op.create_check_constraint(
        op.f(CHECK),
        "agent_actions",
        "approved_via IS NULL OR approved_via IN ('web', 'inbox', 'voice')",
    )
