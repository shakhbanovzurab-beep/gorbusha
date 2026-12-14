"""The messaging actor and conversation query shapes."""

from dataclasses import dataclass
from uuid import UUID

from gorbusha.features.workspaces.contracts import AccountKind


@dataclass(frozen=True, slots=True)
class Actor:
    """Who acts: the database, the account and the person."""

    org_id: UUID
    user_id: UUID
    kind: AccountKind


@dataclass(frozen=True, slots=True)
class ConversationQuery:
    """The list's search and keyset page."""

    query: str | None = None
    limit: int = 100
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class Parties:
    """The two accounts of a conversation and the names it was opened with."""

    store_org_id: UUID
    supplier_org_id: UUID
    store_name: str = ""
    supplier_name: str = ""

    @property
    def accounts(self) -> tuple[UUID, UUID]:
        """Both sides; every live frame of the conversation goes to each."""
        return (self.store_org_id, self.supplier_org_id)

    def counterpart(self, org_id: UUID) -> UUID:
        """The other side of the conversation for this account."""
        return self.supplier_org_id if org_id == self.store_org_id else self.store_org_id

    def name_of(self, org_id: UUID) -> str:
        """The name this side had when the conversation opened."""
        return self.store_name if org_id == self.store_org_id else self.supplier_name
