"""Columns that hold ciphertexts of the Fernet key ring, declared on the model itself.

A model writes `sealed_column(RowOwner(...))` instead of a plain binary column. The mark is all
the key pass (`core/crypto/reencryption.py`) needs: a new sealed column is re-encrypted on a
key change without being listed anywhere else. `RowOwner` names the columns row-level security
checks on a write, so the pass writes each row in its owner's scope.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final
from uuid import UUID

from sqlalchemy import Column, LargeBinary, RowMapping, Table
from sqlalchemy.orm import MappedColumn, mapped_column

from gorbusha.core.kernel.tenancy import TenancyScope

SEALED_INFO_KEY: Final = "sealed_for"


class SealedTableError(Exception):
    """A table's sealed columns are declared in a way the key pass cannot walk."""


@dataclass(frozen=True, slots=True)
class RowOwner:
    """The columns that name a row's person and company; neither for the platform's own rows."""

    user: str | None = None
    org: str | None = None


# Таблица платформы: без владельца и без политики строк, обход тенантов ей не нужен.
PLATFORM_ROWS: Final = RowOwner()


def sealed_column(owner: RowOwner) -> MappedColumn[Any]:
    """A binary column of ciphertexts under the key ring; nullability comes from `Mapped`."""
    return mapped_column(LargeBinary, info={SEALED_INFO_KEY: owner})


@dataclass(frozen=True, slots=True)
class SealedTable:
    """A table with sealed columns, the key its rows are walked by, and their owner."""

    table: Table
    key: Column[Any]
    columns: tuple[Column[Any], ...]
    owner: RowOwner

    @property
    def name(self) -> str:
        """The table's name, the label of its metric."""
        return self.table.name

    @property
    def owner_columns(self) -> tuple[Column[Any], ...]:
        """The columns a row's scope is read from."""
        names = (self.owner.user, self.owner.org)
        return tuple(self.table.c[name] for name in names if name is not None)

    def scope_of(self, row: RowMapping) -> TenancyScope:
        """The tenancy scope a row is written in."""
        return TenancyScope(self._id(row, self.owner.user), self._id(row, self.owner.org))

    def _id(self, row: RowMapping, name: str | None) -> UUID | None:
        if name is None:
            return None
        value: UUID | None = row[self.table.c[name]]
        return value


def sealed_tables(tables: Iterable[Table]) -> tuple[SealedTable, ...]:
    """The tables that have sealed columns; a declaration the pass cannot walk is an error."""
    found = []
    for table in tables:
        columns = tuple(column for column in table.columns if SEALED_INFO_KEY in column.info)
        if not columns:
            continue
        owners = {column.info[SEALED_INFO_KEY] for column in columns}
        keys = tuple(table.primary_key.columns)
        if len(owners) != 1 or len(keys) != 1:
            message = f"{table.name}: нужны один владелец строк и ключ из одного столбца"
            raise SealedTableError(message)
        [owner], [key] = owners, keys
        if not {owner.user, owner.org} - {None} <= set(table.columns.keys()):
            message = f"{table.name}: в таблице нет столбца владельца, названного у шифртекста"
            raise SealedTableError(message)
        found.append(SealedTable(table, key, columns, owner))
    return tuple(found)
