"""Indexes built and dropped on a table in use without stopping its writers (ADR 0126).

A plain `CREATE INDEX` holds every write to the table for the whole build. PostgreSQL builds
an index `CONCURRENTLY` only outside a transaction, so these helpers end the transaction of
the revision: a revision that calls one does nothing else. An interrupted build leaves an
invalid index that costs every write and serves no read; the next run drops it and starts
over, so a revision stopped halfway is simply run again.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Final

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import quote

# Построение ждёт давние транзакции, но записи и чтения при этом не держит: можно подождать.
BUILD_LOCK_TIMEOUT: Final = "5min"
IS_INVALID = sa.text(
    "SELECT EXISTS (SELECT 1 FROM pg_index WHERE indexrelid = to_regclass(:index) "
    "AND NOT indisvalid)"
)
READ_LOCK_TIMEOUT = sa.text("SELECT current_setting('lock_timeout')")
SET_LOCK_TIMEOUT = sa.text("SELECT set_config('lock_timeout', :value, false)")


def create_index_concurrently(
    name: str,
    table: str,
    columns: Sequence[str],
    *,
    unique: bool = False,
    where: sa.TextClause | None = None,
) -> None:
    """Build an index while the table is read and written; an existing valid one is kept.

    Not for a partitioned table: PostgreSQL builds those only partition by partition.
    """
    with _outside_transaction():
        if op.get_bind().scalar(IS_INVALID, {"index": f"public.{quote(name)}"}):
            _drop(name)
        op.create_index(
            name,
            table,
            list(columns),
            unique=unique,
            postgresql_where=where,
            postgresql_concurrently=True,
            if_not_exists=True,
        )


def drop_index_concurrently(name: str) -> None:
    """Drop an index without waiting in front of the table's queries; absent is fine."""
    with _outside_transaction():
        _drop(name)


def _drop(name: str) -> None:
    op.drop_index(name, postgresql_concurrently=True, if_exists=True)


@contextmanager
def _outside_transaction() -> Iterator[None]:
    """Commit the revision's transaction, run the block without one, restore `lock_timeout`."""
    with op.get_context().autocommit_block():
        connection = op.get_bind()
        previous = connection.scalar(READ_LOCK_TIMEOUT)
        connection.execute(SET_LOCK_TIMEOUT, {"value": BUILD_LOCK_TIMEOUT})
        try:
            yield
        finally:
            connection.execute(SET_LOCK_TIMEOUT, {"value": previous})
