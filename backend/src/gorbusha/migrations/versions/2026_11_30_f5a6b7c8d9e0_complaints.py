"""Complaints about suppliers and stores, their evidence and processing history.

The tables are account rows with company isolation and a second operator policy that admits
every row while `app.operator` is on, as support's tables do. Each home numbers its own
complaints; the public reference carries the home.
"""

from typing import Any

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    drop_function,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    open_function,
    revoke_from_application,
    revoke_from_sweeper,
    run_ddl,
    runs_in,
)

revision: str = "f5a6b7c8d9e0"
down_revision: str | None = "e4f5a6b7c8d9"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TARGETS = "'supplier', 'store'"
REASONS = "'fraud', 'rules', 'false_info', 'service', 'suspicious', 'other'"
STATUSES = "'new', 'reviewing', 'confirmed', 'rejected', 'closed'"
EVENTS = "'status', 'comment', 'request_info', 'warning', 'restrict', 'block', 'unblock'"
TABLES = ("complaints", "complaint_attachments", "complaint_events")
OPERATOR_POLICY = "complaints_operator_access"
GRANT_SEQUENCE = "GRANT USAGE, SELECT ON SEQUENCE %(sequence)s TO %(role)s"
CREATE_OPERATOR_POLICY = (
    "CREATE POLICY %(policy)s ON %(table)s TO %(role)s "
    "USING (app_operator()) WITH CHECK (app_operator())"
)
DROP_POLICY = "DROP POLICY %(policy)s ON %(table)s"
MEMBERS_FUNCTION = """
CREATE FUNCTION complaints_account_members(account uuid)
RETURNS TABLE (user_id uuid, job_title text, is_owner boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
  SELECT m.user_id, m.job_title, m.is_owner
  FROM public.memberships AS m
  WHERE m.org_id = account AND m.state = 'active'
  ORDER BY m.joined_at, m.id
$$
"""


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


def _complaints_table() -> None:
    """The complaint rows, their indexes and the one open complaint per target."""
    op.create_table(
        "complaints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("reporter_name", sa.Text(), server_default="", nullable=False),
        sa.Column("reporter_email", sa.Text(), server_default="", nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("target_name", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="new", nullable=False),
        sa.Column("resolution", sa.Text(), server_default="", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaints")),
        sa.UniqueConstraint("number", name=op.f("uq_complaints_number")),
        check("complaints", f"target_type IN ({TARGETS})", "target_known"),
        check("complaints", f"reason IN ({REASONS})", "reason_known"),
        check("complaints", f"status IN ({STATUSES})", "status_known"),
        check("complaints", "length(target_name) BETWEEN 1 AND 200", "target_name_length"),
        check("complaints", "length(reason) <= 32", "reason_length"),
        check("complaints", "length(description) BETWEEN 1 AND 5000", "description_length"),
        check("complaints", "length(resolution) <= 5000", "resolution_length"),
    )
    op.create_index("ix_complaints_account", "complaints", ["account_id", "created_at"])
    op.create_index("ix_complaints_status", "complaints", ["status", "created_at"])
    op.create_index("ix_complaints_target", "complaints", ["target_id", "created_at"])
    op.create_index("ix_complaints_submitter", "complaints", ["submitted_by", "created_at"])
    op.create_index(
        "uq_complaints_open",
        "complaints",
        ["submitted_by", "target_type", "target_id", "reason"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('rejected', 'closed')"),
    )


def _attachments_table() -> None:
    """The files attached to a complaint."""
    op.create_table(
        "complaint_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("complaint_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaint_attachments")),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_complaint_attachments_complaint_id_complaints"),
            ondelete="CASCADE",
        ),
        check("complaint_attachments", "size_bytes BETWEEN 1 AND 10485760", "size_range"),
        check("complaint_attachments", "length(name) BETWEEN 1 AND 255", "name_length"),
        check(
            "complaint_attachments",
            "length(content_type) BETWEEN 1 AND 255",
            "content_type_length",
        ),
        check("complaint_attachments", "length(object_key) BETWEEN 1 AND 1024", "key_length"),
    )
    op.create_index("ix_complaint_attachments_complaint", "complaint_attachments", ["complaint_id"])


def _events_table() -> None:
    """The complaint's append-only processing history."""
    op.create_table(
        "complaint_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("complaint_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_name", sa.Text(), server_default="Администратор", nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), server_default="", nullable=False),
        sa.Column("internal", sa.Boolean(), server_default=sa.false(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaint_events")),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_complaint_events_complaint_id_complaints"),
            ondelete="CASCADE",
        ),
        check("complaint_events", f"kind IN ({EVENTS})", "kind_known"),
        check("complaint_events", "length(body) <= 5000", "body_length"),
    )
    op.create_index(
        "ix_complaint_events_complaint", "complaint_events", ["complaint_id", "created_at"]
    )


def _policies(scope: MigrationScope) -> None:
    """Company isolation, the operator policy, the sequence and the members function."""
    for table in TABLES:
        enable_company_isolation(table, "account_id")
        run_ddl(
            CREATE_OPERATOR_POLICY,
            table=table,
            policy=OPERATOR_POLICY,
            role=scope.application_role,
        )
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))
    op.execute(sa.text("CREATE SEQUENCE complaint_number_seq START WITH 1 INCREMENT BY 1 NO CYCLE"))
    run_ddl(GRANT_SEQUENCE, sequence="complaint_number_seq", role=scope.application_role)
    op.execute(sa.text(MEMBERS_FUNCTION))
    open_function("complaints_account_members", ("uuid",), (scope.application_role,))


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the complaints tables, their sequence and the operator policy."""
    _complaints_table()
    _attachments_table()
    _events_table()
    _policies(scope)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the complaints tables, their sequence and the operator policy."""
    drop_function("complaints_account_members", ("uuid",))
    op.execute(sa.text("DROP SEQUENCE complaint_number_seq"))
    for table in reversed(TABLES):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        run_ddl(DROP_POLICY, table=table, policy=OPERATOR_POLICY)
        disable_company_isolation(table)
        op.drop_table(table)
