"""The account a complaint route acts for (moderation plan)."""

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
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountKind,
    Permission,
    Viewer,
    choose_account,
)


@dataclass(frozen=True, slots=True)
class ComplaintAccess:
    """The panel's home and account, with its kind."""

    home: Home
    account_id: UUID
    user_id: UUID
    kind: AccountKind
    viewer: Viewer


ComplaintDependency = Callable[..., Awaitable[ComplaintAccess]]


def require_complaints(
    transactions: HomeTransactions, ports: PortDirectory
) -> ComplaintDependency:
    """The account with the cabinet right; suppliers and stores both may complain."""
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> ComplaintAccess:
        async with transactions.begin(
            TenancyScope(person.home, person.user_id), read_only=True
        ) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, Permission.CABINET)
        return ComplaintAccess(
            home=person.home,
            account_id=membership.org_id,
            user_id=person.user_id,
            kind=membership.kind,
            viewer=Viewer(
                user_id=person.user_id,
                account_id=membership.org_id,
                permissions=membership.permissions,
            ),
        )

    return dependency
