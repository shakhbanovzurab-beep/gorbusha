"""Operator roles go, in every home: one admin signs in from the environment (ADR 0049)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    grant_to_application,
    revoke_from_application,
)

revision: str = "8bf7fd2e1bd6"
down_revision: str | None = "f5f591e8d3fd"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Drop the roles: no account is an operator any more."""
    revoke_from_application(scope, "operator_roles")
    op.drop_table("operator_roles")


def downgrade(scope: MigrationScope) -> None:
    """Create the roles table again, empty; roles given before are not restored."""
    op.create_table(
        "operator_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("granted_by", sa.Uuid(), nullable=True),
        sa.Column(
            "granted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "role IN ('owner', 'support', 'finance', 'platform', 'releases', 'read_only')",
            name=op.f("ck_operator_roles_role_known"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_operator_roles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "role", name="pk_operator_roles"),
    )
    op.create_index("ix_operator_roles_role", "operator_roles", ["role"])
    grant_to_application(scope, "operator_roles", ("SELECT", "INSERT", "DELETE"))
