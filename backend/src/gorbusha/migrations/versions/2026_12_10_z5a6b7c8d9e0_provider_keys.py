"""The operator's encrypted OpenRouter token in the EU platform home (ADR 0092).

Only the application role reads and writes it; the value is ciphertext, sealed with the
process's Fernet ring. It never appears in logs, API answers or this migration.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope, grant_to_application, runs_in
from gorbusha.core.kernel.homes import Home

revision: str = "z5a6b7c8d9e0"
down_revision: str | None = "z4e5f6a7b8c9"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = (Home.EU,)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the encrypted token table and let the application keep it current."""
    op.create_table(
        "ai_provider_keys",
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("hint", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("provider", name=op.f("pk_ai_provider_keys")),
        sa.CheckConstraint("length(provider) BETWEEN 1 AND 32", name=op.f("provider_length")),
    )
    grant_to_application(scope, "ai_provider_keys", ("SELECT", "INSERT", "UPDATE", "DELETE"))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the token table."""
    del scope
    op.drop_table("ai_provider_keys")
