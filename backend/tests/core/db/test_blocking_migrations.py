"""Revisions change tables in use without stopping their reads and writes (§17, ADR 0126).

A revision may do anything to a table it creates itself. On an earlier table an index is
built concurrently, a constraint is added NOT VALID and validated by a later revision, and
nothing rewrites or scans the table under its strongest lock. Revisions up to the baseline
ran on tables too small to matter and are not judged.
"""

import re

import pytest

from gorbusha.core.db.migrations import MigrationHistory
from tests.harness.run_slot import RunSlot

BASELINE = "d8f2b6c4a1e7"
NAME = r'(?:public\.)?"?(?P<table>\w+)"?'
CREATED = re.compile(rf"\bCREATE TABLE (?:IF NOT EXISTS )?{NAME}", re.IGNORECASE)
FLAGS = re.IGNORECASE | re.DOTALL
BLOCKING = {
    "индекс без CONCURRENTLY": re.compile(
        rf"\bCREATE (?:UNIQUE )?INDEX (?!CONCURRENTLY)(?:IF NOT EXISTS )?\S+ ON {NAME}", FLAGS
    ),
    "ограничение без NOT VALID": re.compile(
        rf"\bALTER TABLE (?:ONLY )?{NAME}\s+ADD (?:CONSTRAINT \S+ )?(?:CHECK|FOREIGN KEY)"
        r"(?!.*\bNOT VALID\b)",
        FLAGS,
    ),
    "уникальность не по готовому индексу": re.compile(
        rf"\bALTER TABLE (?:ONLY )?{NAME}\s+ADD (?:CONSTRAINT \S+ )?(?:UNIQUE|PRIMARY KEY)"
        r"(?!\s+USING INDEX)",
        FLAGS,
    ),
    "проверка всех строк на NOT NULL": re.compile(
        rf"\bALTER TABLE (?:ONLY )?{NAME}\s+ALTER (?:COLUMN )?\S+ SET NOT NULL", FLAGS
    ),
    "смена типа переписывает таблицу": re.compile(
        rf"\bALTER TABLE (?:ONLY )?{NAME}\s+ALTER (?:COLUMN )?\S+ (?:SET DATA )?TYPE\b", FLAGS
    ),
}


def blocking_steps(statements: tuple[str, ...]) -> list[str]:
    """What a revision's statements would block on tables it did not create."""
    own = {match["table"] for sql in statements for match in CREATED.finditer(sql)}
    return [
        f"{match['table']}: {what}"
        for sql in statements
        for what, pattern in BLOCKING.items()
        for match in pattern.finditer(sql)
        if match["table"] not in own
    ]


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE INDEX ix_a ON orders (id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_a ON public.orders (id)",
        "ALTER TABLE orders ADD CONSTRAINT fk FOREIGN KEY(a) REFERENCES b (id)",
        "ALTER TABLE orders ADD CONSTRAINT ck CHECK (a > 0)",
        "ALTER TABLE orders ADD CONSTRAINT uq UNIQUE (a)",
        "ALTER TABLE orders ALTER COLUMN a SET NOT NULL",
        "ALTER TABLE orders ALTER COLUMN a TYPE BIGINT",
    ],
)
def test_a_blocking_step_is_found_unless_the_table_is_new(statement: str) -> None:
    assert len(blocking_steps((statement,))) == 1
    assert blocking_steps(("CREATE TABLE orders (id uuid)", statement)) == []


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_a ON orders (id)",
        "ALTER TABLE orders ADD CONSTRAINT ck CHECK (a > 0) NOT VALID",
        "ALTER TABLE orders ADD CONSTRAINT uq UNIQUE USING INDEX ix_a",
        "ALTER TABLE orders VALIDATE CONSTRAINT ck",
        "ALTER TABLE orders ADD COLUMN a INTEGER",
    ],
)
def test_a_step_that_lets_queries_through_is_allowed(statement: str) -> None:
    assert blocking_steps((statement,)) == []


async def test_revisions_after_the_baseline_block_no_table_in_use(run_slot: RunSlot) -> None:
    ran = run_slot.migrations.revisions
    order = list(ran)
    judged = order[order.index(BASELINE) + 1 :]

    assert set(order) == MigrationHistory.load().revisions
    assert judged
    assert {
        revision: steps for revision in judged if (steps := blocking_steps(ran[revision]))
    } == {}
