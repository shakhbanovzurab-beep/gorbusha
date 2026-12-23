"""What every whiteboard write of Leo's shares: the board's account, its rows, its effect.

A Leo thread can be personal while its board belongs to one of the person's accounts, so a
plan carries the board's account and the effect runs in that account's scope, never in the
thread's. An effect runs once per action item; a board or element gone since the plan is
answered `not_found`.
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from pydantic import BaseModel, JsonValue
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolErrorCode, ToolResult
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.whiteboards.application.boards import Access, Whiteboards, visible_to
from gorbusha.features.whiteboards.channels.agent_access import board_access
from gorbusha.features.whiteboards.infrastructure.records import Scene, Whiteboard

UNNAMED = "…"


@dataclass(frozen=True, slots=True)
class EffectCall[O: BaseModel]:
    """One execution of a write: the action's key, the tool and the result it stores."""

    key: str
    tool: str
    output: type[O]


def planned(
    access: Access, board_id: UUID, data: Mapping[str, JsonValue] | None = None
) -> PlannedEffect:
    """A write on one board, bound to the board's account."""
    account_id = access.account_id
    bound: dict[str, JsonValue] = {"account_id": None if account_id is None else str(account_id)}
    return PlannedEffect((str(board_id),), {**bound, **(data or {})}, org_id=account_id)


def board_of(effect: PlannedEffect) -> UUID:
    """The board a planned write names."""
    return UUID(effect.targets[0])


def not_found(code: str = "whiteboard_not_found") -> AppError:
    """The board, or a part of it, is gone or not the person's."""
    return AppError(code, HTTPStatus.NOT_FOUND)


class BoardEffects:
    """Finds a write's board, and runs its effect once in the board's own scope."""

    def __init__(
        self,
        transactions: Transactions,
        boards: Whiteboards,
        items: ActionItems,
        ports: PortDirectory,
    ) -> None:
        self._transactions = transactions
        self.boards = boards
        self._items = items
        self._ports = ports

    async def access(self, context: ToolContext, board_id: UUID) -> Access | None:
        """The person's access to the board, personal or through one of their accounts."""
        return await board_access(self._transactions, self._ports, self.boards, context, board_id)

    async def title(self, context: ToolContext, board_id: UUID) -> str:
        """The board's title for a card; a board gone since the plan has none."""
        access = await self.access(context, board_id)
        if access is None:
            return UNNAMED
        try:
            return (await self.boards.read(access, board_id)).title
        except AppError:
            return UNNAMED

    async def run[O: BaseModel](
        self,
        effect: PlannedEffect,
        context: ToolContext,
        call: EffectCall[O],
        change: Callable[[AsyncSession, Access, Whiteboard], Awaitable[O]],
    ) -> ToolResult[O]:
        """Change the locked board once for the action's key; a repeat answers the same."""
        user = context.scope.user_id
        if user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        account = effect.data.get("account_id")
        access = Access(user, None if account is None else UUID(str(account)))

        async def once(session: AsyncSession) -> O:
            board = await _locked_board(session, access, board_of(effect))
            result = await change(session, access, board)
            board.updated_at = datetime.now(UTC)
            await session.flush()
            return result

        try:
            async with self._transactions.begin(TenancyScope(user, access.account_id)) as session:
                outcome = await self._items.once(
                    session, (call.key, call.tool, 1), call.output, lambda: once(session)
                )
            return ToolResult(outcome)
        except AppError as error:
            missing = error.status == HTTPStatus.NOT_FOUND
            return ToolResult.failed(ToolErrorCode.NOT_FOUND if missing else ToolErrorCode.FAILED)


async def _locked_board(session: AsyncSession, access: Access, board_id: UUID) -> Whiteboard:
    board = await session.scalar(
        select(Whiteboard).where(Whiteboard.id == board_id, visible_to(access)).with_for_update()
    )
    if board is None:
        raise not_found()
    return board


async def locked_scene(session: AsyncSession, board_id: UUID) -> Scene | None:
    """The board's scene under its row lock; a board nobody drew on has none."""
    return await session.scalar(
        select(Scene).where(Scene.whiteboard_id == board_id).with_for_update()
    )


def redraw(scene: Scene, elements: list[dict[str, object]], user_id: UUID) -> None:
    """The scene's next version with these elements.

    The list and every changed element are new objects: a JSONB column edited in place looks
    unchanged to SQLAlchemy and is never written.
    """
    scene.elements = elements
    scene.version += 1
    scene.updated_by = user_id
    scene.updated_at = datetime.now(UTC)
