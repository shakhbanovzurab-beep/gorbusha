"""Transactions the database broke off for a reason that passes by itself.

A deadlock's victim, a statement over its time limit and a connection that died midway say
nothing about the request: the same transaction may commit a second later. They reach the
client as 503 with `Retry-After` and a task as a transient failure, which is delivered
again; as unclassified driver errors they were a 500 and a dead letter.

Only the transaction that failed is reported: whether a `COMMIT` lost with its connection
had been applied is unknown, which is why every retried write is idempotent (§14 rule 5).
"""

from collections.abc import Mapping
from typing import Final

from sqlalchemy import exc

from gorbusha.core.db.metrics import UnavailableReason

# SQLSTATE по документации PostgreSQL; класс 08 — обрыв связи, им отвечает и PgBouncer.
# 55P03 здесь нет: NOWAIT и lock_timeout — ожидаемый ответ, его разбирает тот, кто спросил.
INTERRUPTED_STATES: Final[Mapping[str, UnavailableReason]] = {
    "40001": "conflict",
    "40P01": "deadlock",
    "57014": "statement_timeout",
    "25P03": "connection_lost",
    "53300": "connection_lost",
    "57P01": "connection_lost",
    "57P02": "connection_lost",
    "57P03": "connection_lost",
}
CONNECTION_CLASS: Final = "08"


def interruption(error: exc.DBAPIError) -> UnavailableReason | None:
    """Why the database broke the transaction off, or None for an error a retry repeats."""
    state = getattr(error.orig, "sqlstate", None)
    if isinstance(state, str):
        if state.startswith(CONNECTION_CLASS):
            return "connection_lost"
        return INTERRUPTED_STATES.get(state)
    # Без кода приходит и обрыв, и ошибка драйвера в самом запросе: обрыв отмечает SQLAlchemy.
    return "connection_lost" if error.connection_invalidated else None
