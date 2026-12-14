"""Leo's `messages` toolset as the model sees it: arguments, results and specs (G4.2).

What a counterpart writes in a conversation is another company's text, so both reads carry
the `message:foreign` label: Leo wraps the result with it and the run's taint rises (Leo §7.4)
— no change prepared after it runs without the person's card (ADR 0098 LO-D2). Every write
reaches the other company, so none of them runs without a card: a sent message is compensable,
an edit the other side has seen is too, and a deletion is irreversible.
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.messaging.channels import agent_previews as words

TOOLSET: Final = "messages"
BUDGET: Final = 4_000


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class ConversationsArgs(Strict):
    query: str | None = Field(
        default=None, max_length=120, description="Words of the counterparty's name."
    )
    limit: int = Field(default=10, ge=1, le=30, description="How many conversations to return.")


class ConversationItem(BaseModel):
    id: UUID = Field(description="The conversation's id.")
    counterpart: str = Field(description="The other side's name.")
    last_text: str | None = Field(description="The last message's text; null when empty.")
    last_at: datetime | None = Field(description="When the last message was sent.")
    unread: int = Field(description="Messages this account has not read.")
    pinned: bool = Field(description="Whether the conversation is pinned.")


class ConversationsOutput(BaseModel):
    conversations: list[ConversationItem] = Field(description="Conversations, pinned first.")


class HistoryArgs(Strict):
    conversation_id: UUID = Field(description="The conversation id from messages.conversations.")
    limit: int = Field(default=20, ge=1, le=50, description="How many messages to return.")


class MessageItem(BaseModel):
    id: UUID = Field(description="The message's id.")
    at: datetime = Field(description="When it was sent.")
    from_me: bool = Field(description="Whether this account sent it.")
    sender: str = Field(description="Who wrote it.")
    kind: str = Field(description="text, image, file or another kind.")
    text: str = Field(description="Its words, when it has any.")


class HistoryOutput(BaseModel):
    messages: list[MessageItem] = Field(description="The newest messages, oldest first.")


class SendMessage(Strict):
    """One text message to send."""

    conversation_id: UUID = Field(description="The conversation id from messages.conversations.")
    text: str = Field(min_length=1, max_length=10_000, description="The message's text.")


class EditMessage(Strict):
    """One of the account's own messages to change."""

    conversation_id: UUID = Field(description="The conversation id.")
    message_id: UUID = Field(description="The message's id from messages.history.")
    text: str = Field(min_length=1, max_length=10_000, description="The new text.")


class DeleteMessages(Strict):
    """One or more of the account's own messages to hide."""

    conversation_id: UUID = Field(description="The conversation id.")
    message_ids: list[UUID] = Field(
        min_length=1, max_length=50, description="The messages to delete, 1 to 50."
    )


class MessageWritten(BaseModel):
    """The messages a write made, changed or hid."""

    message_ids: list[UUID] = Field(description="The messages it touched.")
    conversation_id: UUID = Field(description="Their conversation.")
    text: str | None = Field(description="The new text, for a send or an edit.")


CONVERSATIONS: Final = ToolSpec(
    name="messages.conversations",
    toolset=TOOLSET,
    description=(
        "List the account's messenger conversations, newest first: the other side, the last "
        "message, unread count and pin. Use it to find a conversation before reading it."
    ),
    input=ConversationsArgs,
    output=ConversationsOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
    provenance=Provenance.MESSAGE_FOREIGN,
)
HISTORY: Final = ToolSpec(
    name="messages.history",
    toolset=TOOLSET,
    description=(
        "Read the newest messages of one conversation, oldest first: who wrote, when and "
        "what. Use it to recover agreements, requests and the state of a discussion."
    ),
    input=HistoryArgs,
    output=HistoryOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
    provenance=Provenance.MESSAGE_FOREIGN,
)
SEND: Final = ToolSpec(
    name="messages.send",
    toolset=TOOLSET,
    description=(
        "Send a text message into one of the account's conversations. The person approves a "
        "card with the conversation and the text first."
    ),
    input=SendMessage,
    output=MessageWritten,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE,
    invalidates=("messages",),
    result_budget=600,
    timeout=timedelta(seconds=10),
    previews=(words.MESSAGE,),
)
EDIT_MESSAGE: Final = ToolSpec(
    name="messages.edit",
    toolset=TOOLSET,
    description=(
        "Change the text of one of the account's own messages within the hour. The person "
        "approves the new text first."
    ),
    input=EditMessage,
    output=MessageWritten,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE,
    invalidates=("messages",),
    result_budget=600,
    timeout=timedelta(seconds=10),
    previews=(words.MESSAGE,),
)
DELETE_MESSAGES: Final = ToolSpec(
    name="messages.delete",
    toolset=TOOLSET,
    description=(
        "Hide one or more of the account's own messages. The person approves a card naming "
        "the conversation and how many messages go."
    ),
    input=DeleteMessages,
    output=MessageWritten,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=("messages",),
    result_budget=600,
    timeout=timedelta(seconds=10),
    previews=(words.MESSAGE,),
)
MESSAGING_TOOLS: Final = (CONVERSATIONS, HISTORY, SEND, EDIT_MESSAGE, DELETE_MESSAGES)
