"""A conversation's two sides and the unread rule (G4.1)."""

from uuid import UUID

from gorbusha.features.messaging.domain.messages import ConversationKind

SIDES = ("store", "supplier")


def side_of(store_org_id: UUID, supplier_org_id: UUID, org_id: UUID) -> str:
    """The side the account is on; a foreign account is not in this conversation."""
    if org_id == store_org_id:
        return "store"
    if org_id == supplier_org_id:
        return "supplier"
    raise ValueError("org is not in the conversation")


def counterpart_of(store_org_id: UUID, supplier_org_id: UUID, org_id: UUID) -> UUID:
    """The other account of a direct conversation."""
    return supplier_org_id if org_id == store_org_id else store_org_id


def unread_of(last_read_seq: int, last_seq: int) -> int:
    """How many messages wait after the person's last read one."""
    return max(0, last_seq - max(0, last_read_seq))


def kinds_for(a: str, b: str) -> tuple[ConversationKind, str, str]:
    """The kind and the store/supplier pair a direct conversation names."""
    if {a, b} != {"store", "supplier"}:
        raise ValueError("a direct conversation joins a store and a supplier")
    return ConversationKind.DIRECT, "store", "supplier"
