"""Alembic environment: run the one history on the connected database (ADR 0094).

Only `gorbusha.core.db.migrations` starts it: the runner passes the migration-role
connection, the application role and the models' metadata. Each revision runs in its own
transaction and receives the `MigrationScope`.
"""

from alembic import context
from sqlalchemy import Connection, MetaData

from gorbusha.core.db.migration_scope import MigrationScope
from gorbusha.core.db.migrations import (
    CONNECTION_ATTRIBUTE,
    METADATA_ATTRIBUTE,
    TARGET_ATTRIBUTE,
    MigrationTarget,
)
from gorbusha.core.db.partitions.policy import is_model_table


def run_migrations() -> None:
    """Configure the context for the database and run the requested revisions."""
    if context.is_offline_mode():
        message = "миграции выполняются только по соединению: SQL-скрипты не поддерживаются"
        raise RuntimeError(message)
    attributes = context.config.attributes
    connection: Connection = attributes[CONNECTION_ATTRIBUTE]
    target: MigrationTarget = attributes[TARGET_ATTRIBUTE]
    metadata: MetaData = attributes[METADATA_ATTRIBUTE]
    context.configure(
        connection=connection,
        target_metadata=metadata,
        transaction_per_migration=True,
        compare_server_default=True,
        # Помесячные партиции — не таблицы моделей: автогенерация их не трогает.
        include_name=is_model_table,
    )
    with context.begin_transaction():
        context.run_migrations(scope=MigrationScope(application_role=target.application_role))


run_migrations()
