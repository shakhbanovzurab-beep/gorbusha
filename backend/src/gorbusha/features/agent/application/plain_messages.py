"""Chat messages of plain text: made for a model's request and read back from it."""

from gorbusha.core.ai.requests import ChatMessage, Role, TextPart


def text_message(role: Role, text: str) -> ChatMessage:
    """One message of plain text."""
    return ChatMessage(role=role, parts=(TextPart(text),))


def text_of(message: ChatMessage) -> str:
    """The text of a message of plain text."""
    return "".join(part.text for part in message.parts if isinstance(part, TextPart))
