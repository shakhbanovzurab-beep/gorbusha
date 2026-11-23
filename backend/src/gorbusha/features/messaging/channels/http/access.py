"""The account behind the messaging routes (G4.2)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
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
class MessagingAccess:
    """The account a conversation route acts for."""

    home: Home
    account_id: UUID
    user_id: UUID
    kind: AccountKind
    viewer: Viewer


MessagingDependency = Callable[..., Awaitable[MessagingAccess]]


def require_member(transactions: HomeTransactions, ports: PortDirectory) -> MessagingDependency:
    """A store or supplier account whose person may use the cabinet."""
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> MessagingAccess:
        async with transactions.begin(
            TenancyScope(person.home, person.user_id), read_only=True
        ) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, Permission.CABINET)
        if membership.kind not in {AccountKind.STORE, AccountKind.SUPPLIER}:
            raise AppError("forbidden", HTTPStatus.FORBIDDEN)
        return MessagingAccess(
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
