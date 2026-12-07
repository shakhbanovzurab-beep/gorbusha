"""The messaging actor and conversation query shapes."""

from dataclasses import dataclass
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.features.workspaces.contracts import AccountKind


@dataclass(frozen=True, slots=True)
class Actor:
    """Who acts: the home, the account and the person."""

    home: Home
    org_id: UUID
    user_id: UUID
    kind: AccountKind


@dataclass(frozen=True, slots=True)
class ConversationQuery:
    """The list's search and keyset page."""

    query: str | None = None
    limit: int = 100
    cursor: str | None = None
