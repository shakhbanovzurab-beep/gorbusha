"""The panel account behind the board routes (G8.2)."""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Annotated

from fastapi import Depends, Header

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, Permission, choose_account


def board_principal(
    transactions: HomeTransactions, ports: PortDirectory
) -> Callable[..., Awaitable[Principal]]:
    """The person with the account their panel acts for; account boards need it."""
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> Principal:
        # A client that names no panel keeps personal boards; the cabinet always names one.
        if portal_role is None:
            return person
        async with transactions.begin(
            TenancyScope(person.home, person.user_id), read_only=True
        ) as session:
            memberships = await ports.get(ACCOUNT_READER).memberships(session, person.user_id)
        try:
            membership = choose_account(memberships, portal_role, Permission.CABINET)
        except AppError:
            # A test's bearer may have no membership; personal boards still work.
            return person
        return replace(person, account_id=membership.org_id)

    return dependency
