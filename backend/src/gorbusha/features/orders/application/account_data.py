"""A person's order drafts, for export and erasure (G2.1)."""

from collections.abc import AsyncIterator, Mapping
from typing import Final, cast

from sqlalchemy import Table, delete, select

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import PersonRows, person_lines, tables_holding
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.infrastructure.records import OrderDraft

OWNER: Final = "orders"
DRAFTS: Final = PersonRows(
    cast("Table", OrderDraft.__table__),
    ("status", "delivery", "payment", "comment", "created_at", "updated_at"),
    key="id",
)
ORDERS_ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER, (TableCoverage("order_drafts", Treatment.ERASE),)
)


class OrdersAccountData:
    """Exports and erases the drafts a person made in their store accounts."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    @property
    def owner(self) -> str:
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """The person's drafts as one JSON Lines file; draft lines go with the draft."""
        yield ExportFile(
            "order_drafts.jsonl",
            person_lines(
                self._transactions,
                TenancyScope(account.home, account.user_id),
                DRAFTS,
                account.user_id,
            ),
        )

    async def erase(self, account: AccountRef) -> None:
        """Delete the person's drafts in every store account; a repeat changes nothing."""
        async with self._transactions.begin(
            TenancyScope(account.home, account.user_id), read_only=True
        ) as session:
            orgs = list(
                await session.scalars(
                    select(OrderDraft.org_id)
                    .where(OrderDraft.user_id == account.user_id)
                    .distinct()
                )
            )
        for org_id in orgs:
            async with self._transactions.begin(
                TenancyScope(account.home, account.user_id, org_id)
            ) as session:
                await session.execute(
                    delete(OrderDraft).where(
                        OrderDraft.org_id == org_id,
                        OrderDraft.user_id == account.user_id,
                    )
                )

    async def copy(self, account: AccountRef, to_home: Home) -> None:
        """A member does not move between homes; identity refuses it first."""
        del account, to_home

    async def manifest(self, account: AccountRef) -> Mapping[str, str]:
        return {}

    async def purge(self, account: AccountRef) -> None:
        del account

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """`order_drafts` while the person still holds one."""
        return await tables_holding(
            self._transactions,
            TenancyScope(account.home, account.user_id),
            (cast("Table", OrderDraft.__table__),),
            account.user_id,
        )
