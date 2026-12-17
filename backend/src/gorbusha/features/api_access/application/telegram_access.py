"""Re-checking a staff Telegram command against the person's live membership."""

from uuid import UUID

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountStatus,
    Permission,
)


async def staff_allowed(
    transactions: Transactions,
    ports: PortDirectory,
    org_id: UUID,
    user_id: UUID,
    text: str,
) -> bool:
    """Whether the connecting person still has the right this command needs."""
    parts = text.strip().split()
    command = parts[0].lower() if parts else ""
    required = (
        Permission.PRICES
        if command in {"/price", "/stock"}
        else Permission.ORDERS
        if command in {"/orders", "/sale"}
        else Permission.CABINET
    )
    async with transactions.begin(TenancyScope(user_id), read_only=True) as session:
        memberships = await ports.get(ACCOUNT_READER).memberships(session, user_id)
    return any(
        item.org_id == org_id
        and item.status is AccountStatus.ACTIVE
        and required in item.permissions
        for item in memberships
    )
