"""The Telegram webhook finds its account before any tenancy exists (G5.6)."""

from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    drop_function,
    open_function,
    runs_in,
)

revision: str = "b3c4d5e6f7a8"
down_revision: str | None = "a2b3c4d5e6f7"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

FUNCTION = """
CREATE FUNCTION api_access_telegram_by_account(target uuid)
RETURNS TABLE (
    account_id uuid, status text, bot_username text, token_ciphertext bytea,
    webhook_secret_ciphertext bytea, chat_id text, events text[], mode text,
    created_by uuid, last_update_id bigint
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT t.account_id, t.status, t.bot_username, t.token_ciphertext,
           t.webhook_secret_ciphertext, t.chat_id, t.events, t.mode,
           t.created_by, t.last_update_id
    FROM public.telegram_connections AS t
    WHERE t.account_id = target
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    op.execute(FUNCTION)
    open_function("api_access_telegram_by_account", ("uuid",), (scope.application_role,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    del scope
    drop_function("api_access_telegram_by_account", ("uuid",))
