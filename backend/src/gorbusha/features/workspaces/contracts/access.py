"""The one access policy of shareable rows, and who reads through it (§7, ADR 0053)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import Permission
from gorbusha.core.access.shareable import ShareableResource
from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.domain.access import AccessLevel, Grantee


@dataclass(frozen=True, slots=True)
class Viewer:
    """The person reading, and the workspace a screen narrows its list to.

    `within` narrows a workspace screen to that workspace; it is not a boundary. Leo never
    sets it: the access policy alone bounds what a person reads (ADR 0053 point 8).
    `account_id` and `permissions` are the Gorbusha account the request acts in; the
    account policy reads them, the retained workspace policy ignores them.
    """

    user_id: UUID
    within: UUID | None = None
    account_id: UUID | None = None
    permissions: frozenset[Permission] = frozenset()


@dataclass(frozen=True, slots=True)
class AccessChange:
    """A new access level and grants for one row of a workspace, by whoever asks for it.

    The policy checks that the actor may manage the row; the platform's admin (`None`)
    may change any row of the workspace.
    """

    resource: ShareableResource
    resource_id: UUID
    org_id: UUID
    level: AccessLevel
    grantees: frozenset[Grantee]
    actor: Viewer | None


class AccessPolicy(Protocol):
    """The one access policy every read and write of a shareable resource goes through (§7)."""

    def readable(self, resource: ShareableResource, viewer: Viewer) -> ColumnElement[bool]:
        """The predicate that admits exactly the rows the viewer may read."""
        ...

    def manageable(self, resource: ShareableResource, viewer: Viewer) -> ColumnElement[bool]:
        """The predicate that admits exactly the rows whose access the viewer may change."""
        ...

    async def filter_readable(
        self,
        session: AsyncSession,
        resource: ShareableResource,
        ids: Collection[UUID],
        viewer: Viewer,
    ) -> frozenset[UUID]:
        """The ids the viewer may read now, in one query: search hits re-checked (§7)."""
        ...

    async def shared_into(
        self,
        session: AsyncSession,
        resource: ShareableResource,
        ids: Collection[UUID],
        viewer: Viewer,
    ) -> Mapping[UUID, UUID]:
        """For someone else's personal rows among `ids` that reach the viewer through a share,
        a workspace each is shared into that admits the viewer: the space Leo names such a
        source by (ADR 0068 AG-D1). The viewer's own rows and workspace rows are absent."""
        ...

    async def set_access(self, session: AsyncSession, change: AccessChange) -> None:
        """Write the level, the grants, the audit row and the event in the caller's transaction.

        The transaction's scope names the workspace. A row the actor may not manage is
        answered as missing; a grantee from outside the workspace is refused.
        """
        ...


ACCESS_POLICY: Final = PortKey[AccessPolicy]("workspaces.access_policy")
ACCOUNT_ACCESS: Final = PortKey[AccessPolicy]("workspaces.account_access")
