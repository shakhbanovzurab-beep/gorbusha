"""Text matching of a conversation list: the counterpart's name and the opened message preview."""

from uuid import UUID

from gorbusha.core.search import matches_search
from gorbusha.features.messaging.application.last_messages import LastMessageFacts
from gorbusha.features.messaging.infrastructure.records import Conversation


def matches_conversation(
    row: Conversation, org_id: UUID, text: str, last: LastMessageFacts | None
) -> bool:
    """Whether the query matches the counterpart's name or the last message the account sees."""
    name = row.supplier_name if row.store_org_id == org_id else row.store_name
    return matches_search(text, [name]) or (
        last is not None and matches_search(text, [name, last.text])
    )
