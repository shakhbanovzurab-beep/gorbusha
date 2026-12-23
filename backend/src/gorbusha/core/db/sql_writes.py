"""One write of the safe SQL subset, rehearsed before it is applied (ADR 0098 LO-D4).

Leo changes catalogue rows by SQL only through a card that says how many rows the statement
changes, so the count must be the database's: the write is rehearsed inside a savepoint that
is rolled back, under the same row-level security, and the card freezes the statement with
the count. Applied later in the caller's transaction — the slice's, beside its idempotency
key — the statement runs once more and must change the same number of rows, or the caller
refuses the change: rows that moved since the card was shown are never changed blind.
"""

from dataclasses import dataclass
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import exc
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.sql_guard import (
    SqlRefusalError,
    check_function_scan,
    check_plan,
    is_write,
    literal,
    mask,
    truncate_target,
    validated,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope

DEFAULT_MAX_LENGTH: Final = 4000
NOT_A_WRITE: Final = "statement_not_write"
FAILED: Final = "query_failed"
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Rehearsal:
    """The statement as it will run, the rows it changes now, or why it may not run."""

    statement: str
    rows: int
    error: str | None = None


class SqlWrites:
    """Rehearses and applies one `INSERT`, `UPDATE`, `DELETE` or `TRUNCATE` over an allowlist."""

    def __init__(
        self,
        transactions: Transactions,
        *,
        allowed_tables: frozenset[str],
        max_length: int = DEFAULT_MAX_LENGTH,
    ) -> None:
        self._transactions = transactions
        self._allowed_tables = allowed_tables
        self._max_length = max_length

    async def rehearse(self, org_id: UUID, sql: str) -> Rehearsal:
        """The rows the statement would change now, in a savepoint rolled back at once."""
        try:
            statement = validated(sql, self._max_length, allow_writes=True)
        except SqlRefusalError as refusal:
            return Rehearsal(sql.strip(), 0, str(refusal))
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            savepoint = await session.begin_nested()
            try:
                rows = await self.apply(session, statement)
            except SqlRefusalError as refusal:
                return Rehearsal(statement, 0, str(refusal))
            except exc.DBAPIError as error:
                # Текст ошибки базы может повторять данные запроса: в журнал — только её вид.
                log.info("Репетиция записи SQL отклонена базой", error_type=type(error).__name__)
                return Rehearsal(statement, 0, FAILED)
            finally:
                await savepoint.rollback()
        return Rehearsal(statement, rows)

    async def apply(self, session: AsyncSession, sql: str) -> int:
        """Run the write in the caller's transaction; the rows it changed. A statement that is
        not a write, or touches a table outside the allowlist, is refused."""
        statement = validated(sql, self._max_length, allow_writes=True)
        table = truncate_target(statement, self._allowed_tables)
        if table is not None:
            # TRUNCATE не знает о безопасности строк: только строки аккаунта, через DELETE.
            execution = f"DELETE FROM public.{table}"  # noqa: S608  # nosec B608 — table is allowlisted
        else:
            plan = await session.scalar(literal(f"EXPLAIN (FORMAT JSON, VERBOSE true) {statement}"))
            check_plan(plan, self._allowed_tables)
            check_function_scan(plan)
            if not is_write(statement, plan):
                raise SqlRefusalError(NOT_A_WRITE)
            execution = statement
        result = await session.execute(literal(execution))
        if "returning" in mask(execution).casefold().split():
            # nosemgrep: len-all-count — строки вернул RETURNING самой записи
            return len(result.all())
        return max(0, getattr(result, "rowcount", 0))
