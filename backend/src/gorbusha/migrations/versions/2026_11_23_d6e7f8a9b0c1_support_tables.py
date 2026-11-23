"""Support tickets, threads, files and canned replies (G7.1).

The account tables carry company isolation on `account_id`; the operator session adds a
second policy that admits every row while `app.operator` is on. Canned replies are
operator content in the EU home. A ticket number comes from a per-home sequence.
"""

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    open_function,
    revoke_from_application,
    revoke_from_sweeper,
    run_ddl,
    runs_in,
)
from gorbusha.core.kernel.homes import Home

revision: str = "d6e7f8a9b0c1"
down_revision: str | None = "c5d6e7f8a9b0"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

STATUSES = "'open', 'awaiting_you', 'resolved'"
CATEGORIES = "'billing', 'bug', 'account', 'feature', 'other'"
AUTHORS = "'you', 'support', 'system'"
KINDS = "'reply', 'note'"
EVENTS = "'acknowledged', 'resolved', 'reopened', 'assigned'"
PRIORITIES = "'low', 'normal', 'high', 'urgent'"
ACCOUNT_TABLES = ("support_tickets", "support_messages", "support_attachments")
OPERATOR_POLICY = "support_operator_access"
GRANT_SEQUENCE = "GRANT USAGE, SELECT ON SEQUENCE %(sequence)s TO %(role)s"
OPERATOR_FUNCTION = """
CREATE FUNCTION app_operator() RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp
AS $$ SELECT coalesce(current_setting('app.operator', true), 'off') = 'on' $$
"""
CREATE_OPERATOR_POLICY = (
    "CREATE POLICY %(policy)s ON %(table)s TO %(role)s "
    "USING (app_operator()) WITH CHECK (app_operator())"
)
DROP_POLICY = "DROP POLICY %(policy)s ON %(table)s"
CANNED_REPLIES = (
    ("Canned greeting", "Здравствуйте, {name}! Спасибо за обращение."),
    (
        "Need more detail",
        "Здравствуйте, {name}! Пришлите, пожалуйста, скриншот и шаги, после которых это произошло.",
    ),
    (
        "Resolved",
        "Здравствуйте, {name}! Исправили — проверьте, пожалуйста. Если что-то осталось, "
        "ответьте в этом обращении.",
    ),
    (
        "Billing",
        "Здравствуйте, {name}! Проверим платёж и вернёмся с ответом в этом обращении.",
    ),
)


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the support tables, the operator policy, the sequence and canned replies."""
    op.execute(sa.text(OPERATOR_FUNCTION))
    open_function("app_operator", (), (scope.application_role, SWEEPER_ROLE))
    _tickets()
    _messages()
    _attachments()
    for table in ACCOUNT_TABLES:
        enable_company_isolation(table, "account_id")
        run_ddl(
            CREATE_OPERATOR_POLICY,
            table=table,
            policy=OPERATOR_POLICY,
            role=scope.application_role,
        )
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))
    op.execute(
        sa.text("CREATE SEQUENCE support_ticket_number_seq START WITH 1 INCREMENT BY 1 NO CYCLE")
    )
    run_ddl(GRANT_SEQUENCE, sequence="support_ticket_number_seq", role=scope.application_role)
    if scope.home is Home.EU:
        _canned_replies(scope)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the support tables, sequence and operator function."""
    op.execute(sa.text("DROP SEQUENCE support_ticket_number_seq"))
    if scope.home is Home.EU:
        revoke_from_application(scope, "support_canned_replies")
        op.drop_table("support_canned_replies")
    for table in reversed(ACCOUNT_TABLES):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        run_ddl(DROP_POLICY, table=table, policy=OPERATOR_POLICY)
        disable_company_isolation(table)
        op.drop_table(table)
    op.execute(sa.text("DROP FUNCTION app_operator()"))


def _tickets() -> None:
    table = "support_tickets"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("account_name", sa.Text(), nullable=False),
        sa.Column("account_email", sa.Text(), nullable=False),
        sa.Column("account_plan", sa.Text(), server_default="free", nullable=False),
        sa.Column("channel", sa.Text(), server_default="web", nullable=False),
        sa.Column("opened_by", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        sa.Column("unread", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("operator_unread", sa.Integer(), server_default="0", nullable=False),
        sa.Column("rating", sa.Text(), nullable=True),
        sa.Column("priority", sa.Text(), server_default="normal", nullable=False),
        sa.Column("assignee_id", sa.Text(), nullable=True),
        moment("operator_read_at", nullable=True),
        sa.Column("last_message", sa.Text(), server_default="", nullable=False),
        sa.Column("last_author", sa.Text(), server_default="you", nullable=False),
        moment("last_message_at", default_now=True),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.UniqueConstraint("number", name=op.f(f"uq_{table}_number")),
        check(table, f"status IN ({STATUSES})", "status_known"),
        check(table, f"category IN ({CATEGORIES})", "category_known"),
        check(table, f"priority IN ({PRIORITIES})", "priority_known"),
        check(table, "rating IS NULL OR rating IN ('good', 'bad')", "rating_known"),
        check(table, "length(subject) BETWEEN 1 AND 120", "subject_length"),
        check(table, "length(account_name) BETWEEN 1 AND 120", "account_name_length"),
        check(table, "length(account_email) <= 254", "account_email_length"),
        check(table, "length(last_message) <= 200", "last_message_length"),
    )
    op.create_index("ix_support_tickets_account", table, ["account_id", "updated_at"])
    op.create_index("ix_support_tickets_status", table, ["status", "updated_at"])
    op.create_index("ix_support_tickets_assignee", table, ["assignee_id", "updated_at"])


def _messages() -> None:
    table = "support_messages"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("author_user_id", sa.Uuid(), nullable=True),
        sa.Column("author_name", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), server_default="reply", nullable=False),
        sa.Column("event", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), server_default="", nullable=False),
        moment("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["support_tickets.id"],
            name=op.f(f"fk_{table}_ticket_id_support_tickets"),
            ondelete="CASCADE",
        ),
        check(table, f"author IN ({AUTHORS})", "author_known"),
        check(table, f"kind IN ({KINDS})", "kind_known"),
        check(table, f"event IS NULL OR event IN ({EVENTS})", "event_known"),
        check(table, "length(body) <= 5000", "body_length"),
        check(table, "length(author_name) <= 120", "author_name_length"),
    )
    op.create_index("ix_support_messages_ticket", table, ["ticket_id", "created_at"])


def _attachments() -> None:
    table = "support_attachments"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        moment("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["support_messages.id"],
            name=op.f(f"fk_{table}_message_id_support_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["support_tickets.id"],
            name=op.f(f"fk_{table}_ticket_id_support_tickets"),
            ondelete="CASCADE",
        ),
        check(table, "size_bytes BETWEEN 1 AND 10485760", "size_range"),
        check(table, "length(name) BETWEEN 1 AND 255", "name_length"),
        check(table, "length(content_type) BETWEEN 1 AND 255", "content_type_length"),
        check(table, "length(object_key) BETWEEN 1 AND 1024", "key_length"),
    )
    op.create_index("ix_support_attachments_message", table, ["message_id"])


def _canned_replies(scope: MigrationScope) -> None:
    table = "support_canned_replies"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        moment("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        check(table, "length(title) BETWEEN 1 AND 120", "title_length"),
        check(table, "length(body) BETWEEN 1 AND 5000", "body_length"),
    )
    grant_to_application(scope, table, ("SELECT",))
    canned = sa.table(
        table,
        sa.column("id", sa.Uuid()),
        sa.column("title", sa.Text()),
        sa.column("body", sa.Text()),
    )
    op.bulk_insert(
        canned,
        [
            {"id": _canned_id(index), "title": title, "body": body}
            for index, (title, body) in enumerate(CANNED_REPLIES, start=1)
        ],
    )


def _canned_id(index: int) -> UUID:
    return UUID(f"00000000-0000-4000-8000-{index:012d}")
