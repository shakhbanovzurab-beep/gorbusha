"""The account behind the mail routes (G8.11)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, Permission, choose_account


@dataclass(frozen=True, slots=True)
class MailAccess:
    home: Home
    account_id: UUID
    user_id: UUID


def require_mail(
    transactions: HomeTransactions, ports: PortDirectory
) -> Callable[..., Awaitable[MailAccess]]:
    """A dependency that resolves the panel's account and admits the cabinet right."""
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> MailAccess:
        async with transactions.begin(
            TenancyScope(person.home, person.user_id), read_only=True
        ) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, Permission.CABINET)
        return MailAccess(person.home, membership.org_id, person.user_id)

    return dependency
