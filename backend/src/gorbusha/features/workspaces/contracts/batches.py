"""Batch reads of public accounts and their owners for cross-tenant directories."""

from collections.abc import Collection, Mapping
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.contracts import PublicAccount


class PublicAccountsReader(Protocol):
    """The public fields of several accounts, through the owner's SECURITY DEFINER function."""

    async def public_accounts(
        self, session: AsyncSession, org_ids: Collection[UUID]
    ) -> Mapping[UUID, PublicAccount]:
        """The public fields of these accounts in one read; missing accounts are absent."""
        ...


class AccountOwnersReader(Protocol):
    """The owner person of accounts, through the owner's SECURITY DEFINER function."""

    async def owners(self, session: AsyncSession, org_ids: Collection[UUID]) -> Mapping[UUID, UUID]:
        """The owner person of each account, in one read; an ownerless account is absent."""
        ...


PUBLIC_ACCOUNTS: Final = PortKey[PublicAccountsReader]("workspaces.public_accounts")
ACCOUNT_OWNERS: Final = PortKey[AccountOwnersReader]("workspaces.account_owners")
