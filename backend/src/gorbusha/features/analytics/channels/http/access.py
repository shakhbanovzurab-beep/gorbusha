"""The account an analytics route acts for (G6.2)."""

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
class AnalyticsAccess:
    """The panel's home and account, with its kind."""

    home: Home
    account_id: UUID
    user_id: UUID
    kind: AccountKind
    viewer: Viewer


AnalyticsDependency = Callable[..., Awaitable[AnalyticsAccess]]


def require_supplier(transactions: HomeTransactions, ports: PortDirectory) -> AnalyticsDependency:
    """The supplier account with the cabinet right; a store is refused."""
    return _require(transactions, ports, AccountKind.SUPPLIER, "supplier_only")


def require_store(transactions: HomeTransactions, ports: PortDirectory) -> AnalyticsDependency:
    """The store account with the cabinet right; a supplier is refused."""
    return _require(transactions, ports, AccountKind.STORE, "store_only")


def _require(
    transactions: HomeTransactions,
    ports: PortDirectory,
    kind: AccountKind,
    refused: str,
) -> AnalyticsDependency:
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> AnalyticsAccess:
        async with transactions.begin(
            TenancyScope(person.home, person.user_id), read_only=True
        ) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, Permission.CABINET)
        if membership.kind is not kind:
            raise AppError(refused, HTTPStatus.FORBIDDEN)
        return AnalyticsAccess(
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
