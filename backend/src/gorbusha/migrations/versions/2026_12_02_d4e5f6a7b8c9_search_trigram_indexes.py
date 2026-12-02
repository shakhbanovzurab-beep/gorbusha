"""Trigram indexes for the cabinet's global search (S07).

`GET /v1/notes?q=`, `/v1/files?q=`, `/v1/orders?q=` and the calendar's `q` use
`ILIKE '%…%'`. Plain B-tree indexes cannot serve a leading wildcard; these GIN indexes
over `pg_trgm` keep a search in a large home from becoming a table scan. The transcript
table is partitioned, so PostgreSQL creates the index on every existing partition and on
the ones added later. The indexes only speed reads, so a downgrade drops them safely.
"""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "d4e5f6a7b8c9"
down_revision: str | None = "b7f3c1d2e9a4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

INDEXES: tuple[tuple[str, str, str], ...] = (
    ("sessions", "ix_sessions_title_trgm", "title"),
    ("meeting_findings", "ix_meeting_findings_text_trgm", "text"),
    ("transcript_segments", "ix_transcript_segments_text_trgm", "text"),
    ("storage_files", "ix_storage_files_name_trgm", "name"),
    ("file_folders", "ix_file_folders_name_trgm", "name"),
    ("calendar_events", "ix_calendar_events_title_trgm", "title"),
    ("calendar_events", "ix_calendar_events_description_trgm", "description"),
    ("mail_messages", "ix_mail_messages_subject_trgm", "subject"),
    ("mail_messages", "ix_mail_messages_from_name_trgm", "from_name"),
    ("mail_messages", "ix_mail_messages_snippet_trgm", "snippet"),
    ("orders", "ix_orders_number_trgm", "number"),
    ("orders", "ix_orders_store_name_trgm", "store_name"),
    ("orders", "ix_orders_supplier_name_trgm", "supplier_name"),
)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add one trigram index per column the global search matches."""
    del scope
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for table, name, column in INDEXES:
        op.create_index(
            name,
            table,
            [column],
            postgresql_using="gin",
            postgresql_ops={column: "gin_trgm_ops"},
        )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop only the search indexes; the data stays untouched."""
    del scope
    for table, name, _column in INDEXES:
        op.drop_index(name, table_name=table)
