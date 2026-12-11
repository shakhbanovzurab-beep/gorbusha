"""The account a calendar route acts for (G8.5)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header

from gorbusha.core.db.transactions import Transactions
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
class CalendarAccess:
    account_id: UUID
    account_kind: AccountKind
    user_id: UUID
    viewer: Viewer


CalendarDependency = Callable[..., Awaitable[CalendarAccess]]


def require_calendar(transactions: Transactions, ports: PortDirectory) -> CalendarDependency:
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> CalendarAccess:
        async with transactions.begin(TenancyScope(person.user_id), read_only=True) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, Permission.CABINET)
        return CalendarAccess(
            account_id=membership.org_id,
            account_kind=membership.kind,
            user_id=person.user_id,
            viewer=Viewer(
                user_id=person.user_id,
                account_id=membership.org_id,
                permissions=membership.permissions,
            ),
        )

    return dependency
