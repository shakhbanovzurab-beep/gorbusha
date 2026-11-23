"""Calendar's part of a person's data: the attendee rows they appear in (G8.5)."""

from collections.abc import AsyncIterator, Mapping
from typing import Final

from sqlalchemy import delete, func, select, text

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import json_lines
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.infrastructure.records import Attendee

OWNER: Final = "calendar"
ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER, (TableCoverage("calendar_attendees", Treatment.ERASE),)
)


class CalendarAccountData:
    """Exports, erases, copies and purges a person's attendee rows."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    @property
    def owner(self) -> str:
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """The person's attendee rows as one JSON Lines file."""
        rows = await self._rows(account)

        async def chunks() -> AsyncIterator[bytes]:
            yield json_lines(rows)

        yield ExportFile("calendar_attendees.jsonl", chunks())

    async def erase(self, account: AccountRef) -> None:
        async with self._transactions.begin(TenancyScope(account.home, account.user_id)) as session:
            await session.execute(delete(Attendee).where(Attendee.user_id == account.user_id))

    async def copy(self, account: AccountRef, to_home: Home) -> None:
        del account, to_home
        # Event ids do not travel between homes; the attendee rows are rebuilt by the target.

    async def manifest(self, account: AccountRef) -> Mapping[str, str]:
        rows = await self._rows(account)
        return {"calendar_attendees": str(len(rows))}

    async def purge(self, account: AccountRef) -> None:
        await self.erase(account)

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        async with self._transactions.begin(
            TenancyScope(account.home, account.user_id), read_only=True
        ) as session:
            left = await session.scalar(
                select(func.count())
                .select_from(Attendee)
                .where(Attendee.user_id == account.user_id)
            )
        return ("calendar_attendees",) if left else ()

    async def _rows(self, account: AccountRef) -> list[dict[str, object]]:
        async with self._transactions.begin(
            TenancyScope(account.home, account.user_id), read_only=True
        ) as session:
            rows = await session.execute(
                text(
                    "SELECT event_id, account_id, response FROM calendar_attendees "
                    "WHERE user_id = :user_id ORDER BY event_id"
                ),
                {"user_id": str(account.user_id)},
            )
            return [dict(row) for row in rows.mappings()]
