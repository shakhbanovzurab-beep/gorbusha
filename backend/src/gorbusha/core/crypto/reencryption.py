"""The key pass: every stored secret under the active Fernet key, and a count of the lost ones.

The pass walks every sealed column of the database (`core/crypto/sealed_columns.py`). A
ciphertext the active key opens is left alone; one an old key opens is re-encrypted under the
active key; one no key opens is counted and never overwritten. So a repeated pass does nothing,
and a pass with no old key configured is a check.

Rows are found by a read-only sweep and written in their owner's scope. A write replaces only
the exact ciphertext that was read: a secret changed meanwhile keeps its new value and is
counted as missed, as is one row-level security hides. An old key may be removed only after a
pass that is `complete`.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

import structlog
from prometheus_client import CollectorRegistry, Gauge
from sqlalchemy import Column, RowMapping, or_, select, update

from gorbusha.core.crypto.key_ring import FernetKeyRing, UndecryptableCiphertextError
from gorbusha.core.crypto.sealed_columns import PLATFORM_ROWS, SealedTable
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope

UNDECRYPTABLE: Final = "gorbusha_undecryptable_secrets"
# Страница расшифровывается в цикле событий: 200 значений — это единицы миллисекунд.
PAGE: Final = 200
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PassResult:
    """What a pass found: secrets read, re-encrypted, changed under it, and opened by no key."""

    checked: int = 0
    renewed: int = 0
    missed: int = 0
    lost: int = 0

    @property
    def complete(self) -> bool:
        """Every secret of the database opens with the active key alone."""
        return not self.missed and not self.lost

    def __add__(self, other: PassResult) -> PassResult:
        return PassResult(
            self.checked + other.checked,
            self.renewed + other.renewed,
            self.missed + other.missed,
            self.lost + other.lost,
        )


@dataclass(frozen=True, slots=True)
class _Renewal:
    column: Column[Any]
    key: object
    old: bytes
    new: bytes


class SecretMetrics:
    """Secrets no key opens, by table, as the last pass counted them."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._lost = Gauge(
            UNDECRYPTABLE, "Secrets no key of the ring decrypts", ["table"], registry=registry
        )

    def undecryptable(self, table: str, count: int) -> None:
        """Set how many of the table's secrets no key opens."""
        self._lost.labels(table=table).set(count)


class SecretReencryption:
    """Walks the sealed tables of the database under the process's key ring."""

    def __init__(
        self,
        transactions: Transactions,
        ring: FernetKeyRing | None,
        tables: Sequence[SealedTable],
        metrics: SecretMetrics,
    ) -> None:
        self._transactions = transactions
        self._ring = ring
        self._tables = tables
        self._metrics = metrics
        for table in tables:
            metrics.undecryptable(table.name, 0)

    async def run(self) -> PassResult:
        """One pass over every sealed table; without a key ring there is nothing to open."""
        total = PassResult()
        if self._ring is None:
            return total
        for table in self._tables:
            result = await self._walk(self._ring, table)
            self._metrics.undecryptable(table.name, result.lost)
            total += result
        log.info(
            "Секреты проверены активным ключом",
            checked=total.checked,
            renewed=total.renewed,
            missed=total.missed,
            lost=total.lost,
        )
        return total

    async def _walk(self, ring: FernetKeyRing, table: SealedTable) -> PassResult:
        total, last = PassResult(), None
        while True:
            rows = await self._page(table, last)
            total += await self._renew(ring, table, rows)
            if len(rows) < PAGE:
                return total
            last = rows[-1][table.key]

    async def _page(self, table: SealedTable, after: object | None) -> Sequence[RowMapping]:
        query = (
            select(table.key, *table.owner_columns, *table.columns)
            .where(or_(*(column.is_not(None) for column in table.columns)))
            .order_by(table.key)
            .limit(PAGE)
        )
        if after is not None:
            query = query.where(table.key > after)
        sweep = table.owner != PLATFORM_ROWS
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=sweep) as session:
            return (await session.execute(query)).mappings().all()

    async def _renew(
        self, ring: FernetKeyRing, table: SealedTable, rows: Sequence[RowMapping]
    ) -> PassResult:
        checked = lost = 0
        due: dict[TenancyScope, list[_Renewal]] = defaultdict(list)
        for row in rows:
            for column in table.columns:
                old = row[column]
                if old is None:
                    continue
                checked += 1
                try:
                    new = ring.renewed(old)
                except UndecryptableCiphertextError:
                    lost += 1
                    log.error(
                        "Секрет не расшифровывается ни одним ключом кольца",
                        table=table.name,
                        column=column.name,
                    )
                    continue
                if new is not None:
                    due[table.scope_of(row)].append(_Renewal(column, row[table.key], old, new))
        written = 0
        for scope, renewals in due.items():
            written += await self._write(table, scope, renewals)
        missed = sum(len(renewals) for renewals in due.values()) - written
        return PassResult(checked, written, missed, lost)

    async def _write(
        self, table: SealedTable, scope: TenancyScope, renewals: Sequence[_Renewal]
    ) -> int:
        written = 0
        async with self._transactions.begin(scope) as session:
            for renewal in renewals:
                key = await session.scalar(
                    update(table.table)
                    .where(table.key == renewal.key, renewal.column == renewal.old)
                    .values({renewal.column: renewal.new})
                    .returning(table.key)
                )
                written += key is not None
        return written
