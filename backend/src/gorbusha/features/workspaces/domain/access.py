"""Access levels and grantees as a workspace's records name them (§7, ADR 0039 point 4).

Reading does not follow them: a row of an account opens to every member of the account (the
account policy). The names stay because the records of a shared file still carry them until
the file moves to the workspace or its member leaves.
"""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class AccessLevel(StrEnum):
    """The level a row of a workspace is stored with."""

    OWNER = "owner"
    SELECTED = "selected"
    ORGANIZATION = "organization"


class GranteeKind(StrEnum):
    """Who a grant of a `selected` row names."""

    MEMBER = "member"
    TEAM = "team"


@dataclass(frozen=True, slots=True, order=True)
class Grantee:
    """One member (by membership id) or one team a row is granted to."""

    kind: GranteeKind
    id: UUID
