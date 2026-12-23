"""Functions with their owner's rights search temporary objects last (platform audit, 2026-12-23).

PostgreSQL searches the session's temporary schema before every other one unless `search_path`
names it. These functions run with the rights of the schema's owner and named only `pg_catalog` and
`public`, so whoever could run SQL as the application role was able to create a temporary view
called like a real table and have its code executed by the owner, past row-level security. With
`pg_temp` named last a temporary object no longer stands in for a real one.

Only the setting changes; the bodies, signatures and grants stay as they are.
"""

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "f3b8d2a6c4e7"
down_revision: str | None = "d9b2c7e4f1a5"
branch_labels: str | None = None
depends_on: str | None = None

# У каждого имени одна подпись, поэтому ALTER FUNCTION обходится без списка параметров.
FUNCTIONS = (
    "analytics_ecosystem_metrics",
    "api_access_key_by_prefix",
    "api_access_telegram_by_account",
    "billing_plan_holders",
    "files_keys_in_use",
    "files_public_share",
    "invoices_public_link",
    "meetings_live_facts",
    "meetings_room_by_livekit_name",
    "meetings_room_by_token",
    "meetings_shared_meeting",
    "notes_drop_archived_partition",
    "tasks_keep_sticker_values",
    "tasks_start_landed",
    "workspaces_public_account",
    "workspaces_public_avatar_keys",
    "workspaces_public_owners",
    "workspaces_public_stores",
)


def upgrade(scope: MigrationScope) -> None:
    """Search the temporary schema after the real ones."""
    del scope
    _search("pg_catalog, public, pg_temp")


def downgrade(scope: MigrationScope) -> None:
    """The setting of the previous revision."""
    del scope
    _search("pg_catalog, public")


def _search(schemas: str) -> None:
    for name in FUNCTIONS:
        # Имена и схемы — константы этого файла, а не данные.
        statement = f"ALTER FUNCTION public.{name} SET search_path = {schemas}"
        op.execute(statement)  # nosemgrep — постоянный текст ревизии
