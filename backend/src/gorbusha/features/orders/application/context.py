"""Who acts on an order and in which account (G2.4)."""

from dataclasses import dataclass
from uuid import UUID

from gorbusha.features.workspaces.contracts import AccountKind


@dataclass(frozen=True, slots=True)
class ActorContext:
    """Who acts, in which account."""

    org_id: UUID
    user_id: UUID
    kind: AccountKind
