"""The price-list permission dependency: the panel's account with `prices` (G1.2)."""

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
class AccountAccess:
    """The panel's home and viewer; the account id is always present here."""

    home: Home
    account_id: UUID
    user_id: UUID
    kind: AccountKind
    viewer: Viewer


AccountDependency = Callable[..., Awaitable[AccountAccess]]
PricesDependency = AccountDependency


def require_prices(transactions: HomeTransactions, ports: PortDirectory) -> AccountDependency:
    """A dependency that resolves the supplier panel and admits the `prices` right."""
    return _require(transactions, ports, AccountKind.SUPPLIER, Permission.PRICES, "supplier_only")


def require_store(transactions: HomeTransactions, ports: PortDirectory) -> AccountDependency:
    """A dependency that resolves the store panel and admits the `cabinet` right."""
    return _require(transactions, ports, AccountKind.STORE, Permission.CABINET, "store_only")


def _require(
    transactions: HomeTransactions,
    ports: PortDirectory,
    kind: AccountKind,
    permission: Permission,
    refused: str,
) -> AccountDependency:
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> AccountAccess:
        async with transactions.begin(
            TenancyScope(person.home, person.user_id), read_only=True
        ) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, permission)
        if membership.kind is not kind:
            raise AppError(refused, HTTPStatus.FORBIDDEN)
        return AccountAccess(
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
