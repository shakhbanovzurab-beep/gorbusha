"""Who belongs to a workspace, its projects and the seats billing sells it."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.domain.roles import WorkspaceRole

# Сколько человек держит один аккаунт: владелец и продажники (решение владельца, 2026-11-25).
ACCOUNT_TEAM_LIMIT: Final = 5


@dataclass(frozen=True, slots=True)
class ActiveMembership:
    """One workspace a person belongs to, with their role there."""

    org_id: UUID
    membership_id: UUID
    role: WorkspaceRole


class MembershipReader(Protocol):
    """A person's memberships, read in the caller's transaction and never cached (§7)."""

    async def active(self, session: AsyncSession, user_id: UUID) -> tuple[ActiveMembership, ...]:
        """The person's active memberships in the database of the transaction."""
        ...

    async def has_memberships(self, session: AsyncSession, user_id: UUID) -> bool:
        """Whether the person holds an active or hidden membership (the transfer guard)."""
        ...

    async def members(
        self, session: AsyncSession, org_id: UUID, user_ids: Collection[UUID]
    ) -> Mapping[UUID, ActiveMembership]:
        """The active members of an active workspace among `user_ids`, by person.

        Tasks checks an assignee and names its people through it (tasks plan step 3a).
        """
        ...


@dataclass(frozen=True, slots=True)
class WorkspaceFacts:
    """A workspace as other slices name it: its id, its address in the cabinet and its name."""

    org_id: UUID
    slug: str
    name: str


class WorkspaceReader(Protocol):
    """Workspaces and their projects, read in the caller's transaction (tasks plan step 3a)."""

    async def workspaces(
        self, session: AsyncSession, org_ids: Collection[UUID]
    ) -> Mapping[UUID, WorkspaceFacts]:
        """The workspaces among `org_ids` the transaction's person may read."""
        ...

    async def projects(
        self, session: AsyncSession, org_id: UUID, project_ids: Collection[UUID]
    ) -> frozenset[UUID]:
        """The projects of the workspace among `project_ids`."""
        ...


@dataclass(frozen=True, slots=True)
class PaidSeats:
    """The seats billing sells a workspace, and the end of its trial."""

    paid: int
    trial_ends_at: datetime | None


class SeatAllowance(Protocol):
    """Billing's seats of a workspace (fr-15); bound by billing, required for every join."""

    async def seats(self, session: AsyncSession, org_id: UUID) -> PaidSeats:
        """The seats paid for now, read under the workspace's row lock by the caller.

        The daily inv-16 check calls it in a sweep transaction too, so billing grants the
        sweep role `SELECT` on what it reads here.
        """
        ...

    async def start_trial(self, session: AsyncSession, org_id: UUID, seats: int) -> PaidSeats:
        """Start the trial of a new workspace with this many seats."""
        ...


MEMBERSHIP_READER: Final = PortKey[MembershipReader]("workspaces.membership_reader")
WORKSPACE_READER: Final = PortKey[WorkspaceReader]("workspaces.workspace_reader")
SEAT_ALLOWANCE: Final = PortKey[SeatAllowance]("workspaces.seat_allowance")
