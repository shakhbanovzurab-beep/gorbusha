"""The account mailbox: one per supplier or store, connected to Timeweb (G8.11)."""

from typing import Any

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    revoke_from_application,
    runs_in,
)

revision: str = "c9d0e1f2a3b4"
down_revision: str | None = "b7c8d9e0f1a2"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLE = "mailboxes"
STATUSES = "'provisioning', 'ready', 'failed', 'disabled'"


def moment(name: str, *, default_now: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=False,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the mailbox table, its uniqueness and isolation."""
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Text(), server_default="timeweb", nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("local_part", sa.Text(), nullable=False),
        sa.Column("password_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.Text(), server_default="provisioning", nullable=False),
        sa.Column("imap_host", sa.Text(), nullable=False),
        sa.Column("imap_port", sa.Integer(), nullable=False),
        sa.Column("smtp_host", sa.Text(), nullable=False),
        sa.Column("smtp_port", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f(f"fk_{TABLE}_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "length(address) BETWEEN 3 AND 254", name=op.f(f"ck_{TABLE}_address_length")
        ),
        sa.CheckConstraint(f"status IN ({STATUSES})", name=op.f(f"ck_{TABLE}_status_known")),
        sa.CheckConstraint(
            "length(local_part) BETWEEN 1 AND 40", name=op.f(f"ck_{TABLE}_local_part_length")
        ),
        sa.CheckConstraint(
            "imap_port BETWEEN 1 AND 65535", name=op.f(f"ck_{TABLE}_imap_port_range")
        ),
        sa.CheckConstraint(
            "smtp_port BETWEEN 1 AND 65535", name=op.f(f"ck_{TABLE}_smtp_port_range")
        ),
        sa.UniqueConstraint("org_id", name=f"uq_{TABLE}_org"),
        sa.UniqueConstraint("address", name=f"uq_{TABLE}_address"),
    )
    op.create_index(
        "ix_mailboxes_status", TABLE, ["status"], postgresql_where=sa.text("status <> 'ready'")
    )
    enable_company_isolation(TABLE)
    grant_to_application(scope, TABLE)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the mailbox table."""
    revoke_from_application(scope, TABLE)
    disable_company_isolation(TABLE)
    op.drop_table(TABLE)
