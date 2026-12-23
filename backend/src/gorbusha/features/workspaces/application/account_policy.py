"""The account access policy: a row belongs to one account, not to a share level (G0.3).

Gorbusha has no per-resource sharing. A row with an account opens to every member of that
account while the route's permission check admits them; a personal row opens to its owner
alone. Every slice reads through this one policy, whichever port it asks:
`ACCESS_POLICY` and `ACCOUNT_ACCESS` are bound to it.
"""

from collections.abc import Collection, Mapping
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.shareable import ShareableResource
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.workspaces.contracts import AccessChange, Viewer
from gorbusha.features.workspaces.domain.memberships import MembershipState
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)


class AccountAccessPolicy:
    """Reads and manages rows by the viewer's account; no grants and no levels."""

    def readable(self, resource: ShareableResource, viewer: Viewer) -> ColumnElement[bool]:
        """The account's rows plus the viewer's own personal rows.

        Without an explicit account, the viewer's active memberships name the accounts: the
        retained slices call `Viewer(user_id)` and still read exactly their own accounts.
        `within` narrows either answer to the rows of one account.
        """
        rows = self._open_to(resource, viewer)
        if viewer.within is None:
            return rows
        return and_(resource.table.c[resource.org] == viewer.within, rows)

    @staticmethod
    def _open_to(resource: ShareableResource, viewer: Viewer) -> ColumnElement[bool]:
        table = resource.table
        org, owner = table.c[resource.org], table.c[resource.owner]
        personal = and_(org.is_(None), owner == viewer.user_id)
        if viewer.account_id is not None:
            return or_(org == viewer.account_id, personal)
        accounts = (
            select(Membership.org_id)
            .join(Organization, Organization.id == Membership.org_id)
            .where(
                Membership.user_id == viewer.user_id,
                Membership.state == MembershipState.ACTIVE,
                Organization.state == "active",
            )
        )
        return or_(org.in_(accounts), personal)

    def manageable(self, resource: ShareableResource, viewer: Viewer) -> ColumnElement[bool]:
        """A row the viewer may change: the same account boundary (the route checks the right)."""
        return self.readable(resource, viewer)

    async def filter_readable(
        self,
        session: AsyncSession,
        resource: ShareableResource,
        ids: Collection[UUID],
        viewer: Viewer,
    ) -> frozenset[UUID]:
        """The ids the viewer may read now, in one query."""
        if not ids:
            return frozenset()
        row_id = resource.table.c[resource.id]
        query = select(row_id).where(row_id.in_(list(ids)), self.readable(resource, viewer))
        return frozenset(await session.scalars(query))

    async def shared_into(
        self,
        session: AsyncSession,
        resource: ShareableResource,
        ids: Collection[UUID],
        viewer: Viewer,
    ) -> Mapping[UUID, UUID]:
        """Gorbusha has no personal rows shared into an account."""
        del session, resource, ids, viewer
        return {}

    async def set_access(self, session: AsyncSession, change: AccessChange) -> None:
        """Per-resource sharing does not exist in Gorbusha."""
        del session, change
        raise AppError("sharing_not_supported", HTTPStatus.CONFLICT)
