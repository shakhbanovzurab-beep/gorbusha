"""The canonical world of the isolation kit: two accounts and the people that test §7's rules.

For one resource kind it holds the accounts' rows at every level, personal rows shared and not,
and the people each rule turns on: an owner, members, an admin of the other account, a
guest, a removed member, a hidden owner and a stranger. The levels, grants and share records
open nothing any more: they are here so that a read path which still obeys them fails.
"""

import uuid
from dataclasses import dataclass, field

from tests.support.access_model import (
    GrantRow,
    MemberRow,
    ResourceRow,
    ShareRow,
    WorkspaceRow,
    World,
)
from tests.support.share_keys import SHARE_KEYS


@dataclass(slots=True)
class Canon:
    """The canonical world's people, so a test can name who should see what."""

    world: World = field(default_factory=World)
    people: dict[str, uuid.UUID] = field(default_factory=dict)
    workspaces: dict[str, uuid.UUID] = field(default_factory=dict)
    # Членство человека в пространстве: (имя, пространство) → id членства.
    seats: dict[tuple[str, uuid.UUID], uuid.UUID] = field(default_factory=dict)
    team: uuid.UUID = field(default_factory=uuid.uuid4)

    def row(
        self,
        kind: str,
        owner: str,
        place: tuple[uuid.UUID | None, str | None],
    ) -> uuid.UUID:
        """Add a row of the kind in its place — a workspace and a level, or none — and its id."""
        row_id = uuid.uuid4()
        org, access = place
        self.world.rows.append(ResourceRow(row_id, kind, self.people[owner], org, access))
        return row_id

    def grant(
        self, org: uuid.UUID, key: tuple[str, uuid.UUID], grantee: tuple[str, uuid.UUID]
    ) -> None:
        """Grant a row of a workspace to a member or a team."""
        self.world.grants.append(GrantRow(org, key[0], key[1], grantee[0], grantee[1]))


def canonical_world(kind: str) -> Canon:
    """Two accounts and eight people covering every rule of §7 for one resource kind."""
    canon = _people()
    _rows_of(canon, kind)
    return canon


def _people() -> Canon:
    canon = Canon()
    world, people = canon.world, canon.people
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    canon.workspaces.update(a=org_a, b=org_b)
    world.workspaces += [WorkspaceRow(org_a, "active"), WorkspaceRow(org_b, "active")]
    for name, org, role, state in (
        ("alice", org_a, "owner", "active"),
        ("bob", org_a, "member", "active"),
        ("carol", org_a, "member", "active"),
        ("carol", org_b, "admin", "active"),
        ("dan", org_a, "guest", "active"),
        ("erin", org_a, "member", "removed"),
        ("gina", org_a, "owner", "hidden"),
        ("frank", org_b, "owner", "active"),
    ):
        people.setdefault(name, uuid.uuid4())
        canon.seats[name, org] = uuid.uuid4()
        world.members.append(MemberRow(canon.seats[name, org], org, people[name], role, state))
    people["stranger"] = uuid.uuid4()
    seats = canon.seats
    world.teams[canon.team] = (org_a, frozenset({seats["bob", org_a], seats["erin", org_a]}))
    return canon


def _rows_of(canon: Canon, kind: str) -> None:
    """A kind's rows at every level, and personal rows shared and not."""
    org_a, org_b = canon.workspaces["a"], canon.workspaces["b"]
    canon.row(kind, "bob", (org_a, "organization"))
    canon.row(kind, "bob", (org_a, "owner"))
    canon.grant(org_a, (kind, canon.row(kind, "alice", (org_a, "selected"))), ("team", canon.team))
    selected = canon.row(kind, "alice", (org_a, "selected"))
    canon.grant(org_a, (kind, selected), ("member", canon.seats["carol", org_a]))
    canon.row(kind, "erin", (org_a, "organization"))
    canon.row(kind, "frank", (org_b, "organization"))
    canon.row(kind, "alice", (None, None))
    grant_kind = SHARE_KEYS.get(kind)
    if grant_kind is None:
        return
    for owner, org, access, grantee in (
        ("alice", org_a, "organization", None),
        ("gina", org_a, "organization", None),
        ("carol", org_b, "selected", ("member", canon.seats["frank", org_b])),
        ("erin", org_a, "organization", None),
    ):
        shared = canon.row(kind, owner, (None, None))
        # Гранты встречи — под её id, гранты файла — под id элемента знаний.
        key = shared if grant_kind == kind else uuid.uuid4()
        seat = canon.seats[owner, org]
        canon.world.shares.append(ShareRow(kind, shared, org, access, seat, grant_kind, key))
        if grantee is not None:
            canon.grant(org, (grant_kind, key), grantee)
