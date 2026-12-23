"""Batch reads of public accounts and account avatars for cross-tenant directories."""

from collections.abc import Collection, Mapping
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.contracts.accounts import PublicAccount


class PublicAccountsReader(Protocol):
    """The public fields of several accounts, through the owner's SECURITY DEFINER function."""

    async def public_accounts(
        self, session: AsyncSession, org_ids: Collection[UUID]
    ) -> Mapping[UUID, PublicAccount]:
        """The public fields of these accounts in one read; missing accounts are absent."""
        ...


class AccountAvatarReader(Protocol):
    """The account's uploaded avatar, as a short-lived public link."""

    async def urls(
        self, org_ids: Collection[UUID], *, session: AsyncSession | None = None
    ) -> Mapping[UUID, str | None]:
        """A link to each account's avatar, or None when it has none.

        With `session`, the avatar keys are read in the caller's transaction instead of
        opening another connection while the caller holds one.
        """
        ...


class AccountAvatarService(AccountAvatarReader, Protocol):
    """The current account's avatar, changed from its settings."""

    async def set(self, org_id: UUID, user_id: UUID, data: bytes) -> str | None:
        """Store a checked image as the account's avatar and return its link."""
        ...

    async def clear(self, org_id: UUID, user_id: UUID) -> None:
        """Remove the account's avatar."""
        ...

    async def url(self, key: str | None) -> str | None:
        """A link to the stored avatar, or None."""
        ...


PUBLIC_ACCOUNTS: Final = PortKey[PublicAccountsReader]("workspaces.public_accounts")
ACCOUNT_AVATARS: Final = PortKey[AccountAvatarService]("workspaces.account_avatars")
ACCOUNT_AVATAR_URLS: Final = PortKey[AccountAvatarReader]("workspaces.account_avatar_urls")
