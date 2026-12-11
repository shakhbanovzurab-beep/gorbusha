"""Memory's handler of a person's data: their facts, their switch, their summary and the traces
of their refusals.

Every fact — current, waiting or ended — is the person's data: the export lists them with
their kind, status, source and dates, and each refusal's trace with its moment, never their
vectors, which are derived; erasure deletes
every row and the "has memories" bit. A repeat deletes or adds nothing.
"""

from collections.abc import AsyncIterator, Mapping
from typing import Final, cast

from redis.asyncio import Redis
from sqlalchemy import Table, delete

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.model_base import ModelBase
from gorbusha.core.db.person_rows import PersonRows, person_lines, tables_holding, whole_rows
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.memory.infrastructure.presence import has_memories_key
from gorbusha.features.memory.infrastructure.records import (
    MEMORY_MODELS,
    MemoryFactRecord,
    MemoryRefusalRecord,
    MemorySettingsRecord,
    MemorySummaryRecord,
)

OWNER: Final = "memory"
ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER, tuple(TableCoverage(model.__tablename__, Treatment.ERASE) for model in MEMORY_MODELS)
)
# Вектор выводится из утверждения: в архиве он не нужен человеку и не читается.
DERIVED: Final = frozenset({"embedding", "embedding_model"})
KEYS: Final[Mapping[type[ModelBase], str]] = {
    MemoryFactRecord: "id",
    MemorySettingsRecord: "user_id",
    MemorySummaryRecord: "user_id",
    MemoryRefusalRecord: "id",
}


def _table(model: type[ModelBase]) -> Table:
    return cast("Table", model.__table__)


def _exported(model: type[ModelBase]) -> PersonRows:
    rows = whole_rows(_table(model), KEYS[model])
    columns = tuple(name for name in rows.columns if name not in DERIVED)
    return PersonRows(table=rows.table, columns=columns, key=rows.key)


EXPORTED: Final = tuple(_exported(model) for model in MEMORY_MODELS)


class MemoryAccountData:
    """The `core.account_data_handlers` binding of memory."""

    def __init__(self, transactions: Transactions, valkey: Redis) -> None:
        self._transactions = transactions
        self._valkey = valkey

    @property
    def owner(self) -> str:
        """The slice's declaration."""
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """One JSON Lines file per table of the person's rows, without vectors."""
        scope = TenancyScope(account.user_id)
        for rows in EXPORTED:
            lines = person_lines(self._transactions, scope, rows, account.user_id)
            yield ExportFile(f"{rows.table.name}.jsonl", lines)

    async def erase(self, account: AccountRef) -> None:
        """Delete the person's rows and their "has memories" bit."""
        await self.purge(account)

    async def purge(self, account: AccountRef) -> None:
        """Delete the person's rows in the database, then the bit in Valkey."""
        user_id = account.user_id
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            for model in MEMORY_MODELS:
                table = _table(model)
                await session.execute(delete(table).where(table.c.user_id == user_id))
        await self._valkey.delete(has_memories_key(user_id))

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """The tables still holding the person's rows."""
        scope = TenancyScope(account.user_id)
        tables = [_table(model) for model in MEMORY_MODELS]
        return await tables_holding(self._transactions, scope, tables, account.user_id)
