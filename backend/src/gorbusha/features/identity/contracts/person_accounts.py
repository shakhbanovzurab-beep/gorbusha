"""The accounts a person belongs to, as identity shows them (ADR 0119).

Identity stands below every slice that knows accounts, so it names what it needs and
workspaces answers: the profile and the admin's list read a person's accounts through
`PERSON_ACCOUNTS`, in the caller's transaction.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import AccountKind, AccountStatus, JobTitle, Permission
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class AccountBrief:
    """An account as the profile and the admin projection show it.

    `detail` is the supplier's description, the store's profile, or the
    legal name — the one line the admin reads under the company.
    """

    account_id: UUID
    kind: AccountKind
    status: AccountStatus
    name: str
    legal_name: str
    city: str
    detail: str | None
    job_title: JobTitle
    is_owner: bool
    permissions: frozenset[Permission]


class PersonAccounts(Protocol):
    """The active memberships of people, with the fields of each account."""

    async def accounts_of(
        self, session: AsyncSession, user_ids: Collection[UUID]
    ) -> Mapping[UUID, tuple[AccountBrief, ...]]:
        """The active memberships of these people with their account fields.

        The session's tenancy names the person whose rows row-level security admits; the
        admin reads one person at a time. The result keeps membership order (oldest first).
        """
        ...


PERSON_ACCOUNTS: Final = PortKey[PersonAccounts]("identity.person_accounts")
