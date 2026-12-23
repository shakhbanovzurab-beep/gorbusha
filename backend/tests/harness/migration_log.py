"""The SQL each revision ran while the harness upgraded the slot.

Tests read it to check how a revision changes tables in use, without migrating again.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, event

VERSION_STEPS = ("INSERT INTO alembic_version", "UPDATE alembic_version SET version_num='")


class MigrationLog:
    """The statements of the upgrade, grouped by the revision that ran them."""

    def __init__(self) -> None:
        self.revisions: dict[str, tuple[str, ...]] = {}
        self._current: list[str] = []

    def record(self, statement: str) -> None:
        """Keep a statement; the step of the version table closes its revision."""
        if not statement.startswith(VERSION_STEPS):
            self._current.append(statement)
            return
        revision = statement.split("'")[1]
        self.revisions[revision] = tuple(self._current)
        self._current = []


@contextmanager
def recorded(log: MigrationLog) -> Iterator[None]:
    """Record every statement any engine runs inside the block."""

    def statement_ran(*arguments: object) -> None:
        log.record(str(arguments[2]))

    event.listen(Engine, "before_cursor_execute", statement_ran)
    try:
        yield
    finally:
        event.remove(Engine, "before_cursor_execute", statement_ran)
