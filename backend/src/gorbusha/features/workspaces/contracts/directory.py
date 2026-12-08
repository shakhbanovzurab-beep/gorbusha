"""The public store directory: what a supplier may know about a store."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.workspaces.domain.accounts import AccountStatus


@dataclass(frozen=True, slots=True)
class PublicStore:
    """One store's public fields, as the supplier directory lists them."""

    org_id: UUID
    status: AccountStatus
    name: str
    city: str
    phone: str
    profile: str
    registered_at: datetime | None
    avatar_url: str | None = None
    address: str = ""
    contact_name: str = ""
    telegram_username: str = ""


class StoreDirectoryReader(Protocol):
    """Every store of the home, through the owner's SECURITY DEFINER function."""

    async def public_stores(self, session: AsyncSession) -> tuple[PublicStore, ...]:
        """The public fields of every active store of the transaction's home."""
        ...
