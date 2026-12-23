"""The account a draft or order route acts for (G2.2)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountKind,
    Permission,
    Viewer,
    choose_account,
)


@dataclass(frozen=True, slots=True)
class OrderAccess:
    """The panel's start page and account; the kind decides the order projection."""

    account_id: UUID
    user_id: UUID
    kind: AccountKind
    viewer: Viewer

    @property
    def actor(self) -> ActorContext:
        """The person and the side of the order they act for."""
        return ActorContext(self.account_id, self.user_id, self.kind)


AccountDependency = Callable[..., Awaitable[OrderAccess]]


def require_store(transactions: Transactions, ports: PortDirectory) -> AccountDependency:
    """The store account with the `orders` right; a supplier is refused."""
    return _require(transactions, ports, AccountKind.STORE, Permission.ORDERS, "store_only")


def require_orders(transactions: Transactions, ports: PortDirectory) -> AccountDependency:
    """The supplier or store account with the `orders` right."""
    return _require(transactions, ports, None, Permission.ORDERS, "forbidden")


def _require(
    transactions: Transactions,
    ports: PortDirectory,
    kind: AccountKind | None,
    permission: Permission,
    refused: str,
) -> AccountDependency:
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> OrderAccess:
        async with transactions.begin(TenancyScope(person.user_id), read_only=True) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, permission)
        if kind is not None and membership.kind is not kind:
            raise AppError(refused, HTTPStatus.FORBIDDEN)
        return OrderAccess(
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
