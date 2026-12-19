"""Text matching of a conversation list: the counterpart's name and the opened message preview."""

from uuid import UUID

from gorbusha.core.search import matches_search
from gorbusha.features.messaging.infrastructure.records import Conversation
from gorbusha.features.messaging.infrastructure.sealing import BodySeal


def matches_conversation(row: Conversation, org_id: UUID, text: str, seal: BodySeal) -> bool:
    """Whether the query matches the counterpart's name or the last message preview."""
    name = row.supplier_name if row.store_org_id == org_id else row.store_name
    if matches_search(text, [name]):
        return True
    preview = seal.open_text(row.last_message_text, row.last_message_sealed)
    return matches_search(text, [name, preview])
