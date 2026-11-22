"""The account viewer dependency: one account, its permissions and the route's right (G0.3).

A new slice's route depends on `require(permission)` instead of resolving the account
itself. The dependency chooses the panel by `X-Portal-Role` (or the primary account),
refuses a job title that lacks the permission, and hands the slice a `Viewer` whose
`account_id` the account access policy turns into the read predicate.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Header

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.application.team import Team
from gorbusha.features.workspaces.contracts import Viewer
from gorbusha.features.workspaces.domain.accounts import Permission

AccountDependency = Callable[..., Awaitable[Viewer]]


def require(permission: Permission, team: Team, ports: PortDirectory) -> AccountDependency:
    """A dependency that resolves the panel's account and admits only a permission holder."""
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def dependency(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> Viewer:
        membership = await team.require(person, portal_role, permission)
        return Viewer(
            user_id=person.user_id,
            account_id=membership.org_id,
            permissions=membership.permissions,
        )

    return dependency


__all__ = ["AccountDependency", "require"]
