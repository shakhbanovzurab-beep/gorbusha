"""Account rooms: the account's members share a room and everything in it (G8.3).

The original room policy was owner-only. A room with `org_id` now belongs to its account,
so the restrictive policy admits the account's members as well; a personal room keeps its
owner. The company policy underneath still refuses another account's rows.
"""

from typing import Final

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, run_ddl, runs_in

revision: str = "1a2b3c4d5e6f"
down_revision: str | None = "f8a9b0c1d2e3"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLES: Final = (
    "rooms",
    "room_calls",
    "room_bans",
    "room_chat_messages",
    "room_recordings",
    "room_whiteboards",
)
POLICY: Final = "room_scope"
OWNER_POLICY: Final = "room_owner"
CREATE_SCOPE: Final = (
    "CREATE POLICY %(policy)s ON %(table)s AS RESTRICTIVE TO %(role)s "
    "USING (owner_id = (SELECT app_user_id()) OR org_id = (SELECT app_org_id())) "
    "WITH CHECK (owner_id = (SELECT app_user_id()) OR org_id = (SELECT app_org_id()))"
)
CREATE_OWNER: Final = (
    "CREATE POLICY %(policy)s ON %(table)s AS RESTRICTIVE TO %(role)s "
    "USING (owner_id = (SELECT app_user_id())) "
    "WITH CHECK (owner_id = (SELECT app_user_id()))"
)
DROP_POLICY: Final = "DROP POLICY %(policy)s ON %(table)s"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Let an account's members into the account's rooms."""
    for table in TABLES:
        run_ddl(DROP_POLICY, table=table, policy=OWNER_POLICY)
        run_ddl(
            CREATE_SCOPE,
            table=table,
            policy=POLICY,
            role=scope.application_role,
        )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Return the rooms to their owners."""
    for table in TABLES:
        run_ddl(DROP_POLICY, table=table, policy=POLICY)
        run_ddl(
            CREATE_OWNER,
            table=table,
            policy=OWNER_POLICY,
            role=scope.application_role,
        )
