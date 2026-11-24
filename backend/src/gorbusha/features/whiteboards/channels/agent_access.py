"""Which account a board belongs to, for Leo's whiteboard tools (G8.13).

A Leo thread can be Personal while the board it is asked about belongs to one of the
person's accounts. The tool context names the person, not the account, so the tools find the
board across the person's memberships and then work in that board's account scope.
"""

from uuid import UUID

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.whiteboards.application.boards import Access, BoardFacts, Whiteboards
from gorbusha.features.workspaces.contracts import ACCOUNT_READER


async def member_orgs(
    transactions: HomeTransactions, ports: PortDirectory, context: ToolContext
) -> tuple[UUID, ...]:
    """The accounts the person is an active member of, in membership order."""
    user = context.scope.user_id
    if user is None:
        return ()
    async with transactions.begin(
        TenancyScope(context.scope.home, user), read_only=True
    ) as session:
        memberships = await ports.get(ACCOUNT_READER).memberships(session, user)
    return tuple(item.org_id for item in memberships)


async def board_access(
    transactions: HomeTransactions,
    ports: PortDirectory,
    boards: Whiteboards,
    context: ToolContext,
    board_id: UUID,
) -> Access | None:
    """The access to the board, personal first then each account the person belongs to."""
    user = context.scope.user_id
    if user is None:
        return None
    personal = Access(context.scope.home, user, None)
    try:
        await boards.read(personal, board_id)
        return personal
    except AppError:
        pass
    for org in await member_orgs(transactions, ports, context):
        account = Access(context.scope.home, user, org)
        try:
            await boards.read(account, board_id)
            return account
        except AppError:
            continue
    return None


async def visible_boards(
    transactions: HomeTransactions,
    ports: PortDirectory,
    boards: Whiteboards,
    context: ToolContext,
) -> tuple[BoardFacts, ...]:
    """Every board the person sees, personal and in each of their accounts."""
    user = context.scope.user_id
    if user is None:
        return ()
    accesses = [Access(context.scope.home, user, None)]
    accesses.extend(
        Access(context.scope.home, user, org)
        for org in await member_orgs(transactions, ports, context)
    )
    found: dict[UUID, BoardFacts] = {}
    for access in accesses:
        for board in await boards.list(access):
            found.setdefault(board.id, board)
    return tuple(sorted(found.values(), key=lambda item: item.updated_at, reverse=True))
