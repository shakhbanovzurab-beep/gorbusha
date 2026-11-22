"""A person's saved catalogue views, for export and erasure (G1.6b)."""

from collections.abc import AsyncIterator, Mapping
from typing import Final, cast

from sqlalchemy import Table, delete, select

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import PersonRows, person_lines, tables_holding
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.catalog.infrastructure.records import CatalogExport, CatalogView

OWNER: Final = "catalog"
VIEWS: Final = PersonRows(
    cast("Table", CatalogView.__table__),
    ("name", "filters", "sort", "system", "created_at", "updated_at"),
    key="id",
)
EXPORTED_EXPORTS: Final = PersonRows(
    cast("Table", CatalogExport.__table__),
    (
        "state",
        "format",
        "scope",
        "filters",
        "keys",
        "fields",
        "created_at",
        "finished_at",
        "expires_at",
    ),
    key="id",
)
CATALOG_ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER,
    (
        TableCoverage("catalog_views", Treatment.ERASE),
        TableCoverage("catalog_exports", Treatment.ERASE),
    ),
    prefixes=("exports/",),
)


class CatalogAccountData:
    """Exports and erases a member's saved views; the rows stay in their account."""

    def __init__(
        self, transactions: HomeTransactions, objects: Mapping[Home, ObjectStorage]
    ) -> None:
        self._transactions = transactions
        self._objects = objects

    @property
    def owner(self) -> str:
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """The person's saved views as one JSON Lines file."""
        scope = TenancyScope(account.home, account.user_id)
        yield ExportFile(
            "catalog_views.jsonl",
            person_lines(self._transactions, scope, VIEWS, account.user_id),
        )
        yield ExportFile(
            "catalog_exports.jsonl",
            person_lines(self._transactions, scope, EXPORTED_EXPORTS, account.user_id),
        )

    async def erase(self, account: AccountRef) -> None:
        """Delete the person's views in every account they belong to; a repeat changes nothing."""
        async with self._transactions.begin(
            TenancyScope(account.home, account.user_id), read_only=True
        ) as session:
            orgs = list(
                await session.scalars(
                    select(CatalogView.org_id)
                    .where(CatalogView.user_id == account.user_id)
                    .distinct()
                )
            )
        for org_id in orgs:
            async with self._transactions.begin(
                TenancyScope(account.home, account.user_id, org_id)
            ) as session:
                await session.execute(
                    delete(CatalogView).where(
                        CatalogView.org_id == org_id,
                        CatalogView.user_id == account.user_id,
                    )
                )
                await session.execute(
                    delete(CatalogExport).where(
                        CatalogExport.org_id == org_id,
                        CatalogExport.user_id == account.user_id,
                    )
                )
        storage = self._objects.get(account.home)
        if storage is not None:
            keys = [item.key async for item in storage.list_objects(f"exports/{account.user_id}/")]
            if keys:
                await storage.delete_many(keys)

    async def copy(self, account: AccountRef, to_home: Home) -> None:
        """An account member does not move between homes; identity refuses it first."""
        del account, to_home

    async def manifest(self, account: AccountRef) -> Mapping[str, str]:
        return {}

    async def purge(self, account: AccountRef) -> None:
        del account

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """`catalog_views` while the person still holds a row of it."""
        found = await tables_holding(
            self._transactions,
            TenancyScope(account.home, account.user_id),
            (cast("Table", CatalogView.__table__), cast("Table", CatalogExport.__table__)),
            account.user_id,
        )
        storage = self._objects.get(account.home)
        if storage is not None:
            async for _ in storage.list_objects(f"exports/{account.user_id}/"):
                return (*found, "exports/")
        return found
