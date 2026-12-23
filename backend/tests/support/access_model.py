"""The account rules in plain Python: the oracle the SQL policy is compared with (ADR 0123).

A world holds accounts, memberships, teams, rows of shareable resources, and the grants and
share records of the days when a row was opened level by level. The rules are two: a row of an
account opens to every active member of that account while the account stands, and a personal
row to its owner alone. Levels, grants and share records stay in the worlds to prove that they
open nothing.
"""

from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True, slots=True)
class WorkspaceRow:
    id: UUID
    state: str  # active | suspended


@dataclass(frozen=True, slots=True)
class MemberRow:
    id: UUID
    org_id: UUID
    user_id: UUID
    role: str
    state: str  # active | hidden | removed


@dataclass(frozen=True, slots=True)
class ResourceRow:
    id: UUID
    kind: str
    owner: UUID
    org_id: UUID | None
    access: str | None


@dataclass(frozen=True, slots=True)
class ShareRow:
    """A personal row shared into a workspace, with the key its grants are filed under."""

    kind: str
    resource_id: UUID
    org_id: UUID
    access: str
    sharer: UUID
    grant_kind: str
    grant_key: UUID


@dataclass(frozen=True, slots=True)
class GrantRow:
    org_id: UUID
    resource_kind: str
    resource_id: UUID
    grantee_kind: str
    grantee_id: UUID


@dataclass(slots=True)
class World:
    workspaces: list[WorkspaceRow] = field(default_factory=list)
    members: list[MemberRow] = field(default_factory=list)
    # Команда → её пространство и участники (id членств).
    teams: dict[UUID, tuple[UUID, frozenset[UUID]]] = field(default_factory=dict)
    rows: list[ResourceRow] = field(default_factory=list)
    shares: list[ShareRow] = field(default_factory=list)
    grants: list[GrantRow] = field(default_factory=list)

    def is_active_member(self, org_id: UUID, user_id: UUID) -> bool:
        """Whether the person stands in the account and the account itself is not suspended."""
        stands = any(w.id == org_id and w.state == "active" for w in self.workspaces)
        return stands and any(
            m.org_id == org_id and m.user_id == user_id and m.state == "active"
            for m in self.members
        )


def readable(world: World, kind: str, user_id: UUID, within: UUID | None = None) -> set[UUID]:
    """The rows of a kind the person may read, and change; `within` narrows to one account."""
    return {
        row.id
        for row in world.rows
        if row.kind == kind
        and (within is None or row.org_id == within)
        and (
            row.owner == user_id
            if row.org_id is None
            else world.is_active_member(row.org_id, user_id)
        )
    }
