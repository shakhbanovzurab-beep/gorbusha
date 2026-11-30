"""The store account behind the store assortment routes (G11.1)."""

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
    choose_account,
)


@dataclass(frozen=True, slots=True)
class StoreAccess:
    home: Home
    account_id: UUID
    user_id: UUID


StoreDependency = Callable[..., Awaitable[StoreAccess]]


def require_store(transactions: HomeTransactions, ports: PortDirectory) -> StoreDependency:
    """A store account whose member may manage orders, goods and prices."""
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> StoreAccess:
        async with transactions.begin(
            TenancyScope(person.home, person.user_id), read_only=True
        ) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        membership = choose_account(memberships, portal_role, Permission.ORDERS)
        if membership.kind is not AccountKind.STORE:
            raise AppError("store_only", HTTPStatus.FORBIDDEN)
        return StoreAccess(person.home, membership.org_id, person.user_id)

    return dependency
