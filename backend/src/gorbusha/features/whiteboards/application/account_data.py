"""Whiteboards' part of a person's data: boards and their scenes (G8.13)."""

from collections.abc import AsyncIterator
from typing import Final, cast

from sqlalchemy import Table, delete

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import PersonRows, person_lines, tables_holding
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.whiteboards.infrastructure.records import Scene, Whiteboard

OWNER: Final = "whiteboards"
ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER,
    (
        TableCoverage("whiteboards", Treatment.ERASE),
        TableCoverage("whiteboard_scenes", Treatment.ERASE),
    ),
)
BOARD_TABLE: Final = cast("Table", Whiteboard.__table__)
SCENE_TABLE: Final = cast("Table", Scene.__table__)
BOARDS: Final = PersonRows(
    BOARD_TABLE,
    ("id", "user_id", "org_id", "title", "created_at", "updated_at"),
    key="id",
)
SCENES: Final = PersonRows(
    SCENE_TABLE,
    (
        "whiteboard_id",
        "user_id",
        "org_id",
        "version",
        "elements",
        "files",
        "updated_by",
        "updated_at",
    ),
    key="whiteboard_id",
)


class WhiteboardsAccountData:
    """Exports, erases, copies and purges a person's boards and scenes."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    @property
    def owner(self) -> str:
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """The person's boards and scenes as JSON Lines files."""
        scope = TenancyScope(account.user_id)
        yield ExportFile(
            "whiteboards.jsonl",
            person_lines(self._transactions, scope, BOARDS, account.user_id),
        )
        yield ExportFile(
            "whiteboard_scenes.jsonl",
            person_lines(self._transactions, scope, SCENES, account.user_id),
        )

    async def erase(self, account: AccountRef) -> None:
        async with self._transactions.begin(TenancyScope(account.user_id)) as session:
            await session.execute(delete(Scene).where(Scene.user_id == account.user_id))
            await session.execute(delete(Whiteboard).where(Whiteboard.user_id == account.user_id))

    async def purge(self, account: AccountRef) -> None:
        await self.erase(account)

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        return await tables_holding(
            self._transactions,
            TenancyScope(account.user_id),
            (BOARD_TABLE, SCENE_TABLE),
            account.user_id,
        )
