"""Speaker names and meeting title source (2026-12-17)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "c7d9e1f3a5b2"
down_revision: str | None = "318902f38cee"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Keep a speaker's own name and remember who gave a meeting its title."""
    del scope
    op.add_column("meeting_speakers", sa.Column("name", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_meeting_speakers_name_length"),
        "meeting_speakers",
        "name IS NULL OR length(name) BETWEEN 1 AND 120",
    )
    op.add_column(
        "sessions",
        sa.Column("title_source", sa.Text(), server_default="initial", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_sessions_title_source_known"),
        "sessions",
        "title_source IN ('initial', 'model', 'person')",
    )


def downgrade(scope: MigrationScope) -> None:
    """Remove speaker names and the title source."""
    del scope
    op.drop_constraint(op.f("ck_sessions_title_source_known"), "sessions", type_="check")
    op.drop_column("sessions", "title_source")
    op.drop_constraint(op.f("ck_meeting_speakers_name_length"), "meeting_speakers", type_="check")
    op.drop_column("meeting_speakers", "name")
