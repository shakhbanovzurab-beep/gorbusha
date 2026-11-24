"""Leo's `messages` toolset: the account's conversations and their history (G4.2).

Two reads over the account's messenger: the conversation list and one conversation's
messages. The account comes from the thread; the person's rows keep their access checks.
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversations import (
    Actor,
    ConversationQuery,
    Conversations,
)
from gorbusha.features.messaging.application.messages import MessagePage, Messages
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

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
)
MESSAGING_TOOLS: Final = (CONVERSATIONS, HISTORY)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def messaging_tools(
    conversations: Conversations,
    messages: Messages,
    ports: PortDirectory,
    transactions: HomeTransactions,
) -> tuple[ReadTool[ConversationsArgs, ConversationsOutput], ReadTool[HistoryArgs, HistoryOutput]]:

    async def kind_of(context: ToolContext) -> AccountKind | None:
        org = context.scope.org_id
        if org is None:
            return None
        return await _kind(transactions, ports, context.scope.home, org)

    async def list_conversations(
        arguments: ConversationsArgs, context: ToolContext
    ) -> ToolResult[ConversationsOutput]:
        org, user = context.scope.org_id, context.scope.user_id
        if org is None or user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await kind_of(context)
        if kind is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        actor = Actor(context.scope.home, org, user, kind)
        found = await conversations.list(
            actor, ConversationQuery(query=arguments.query, limit=arguments.limit)
        )
        return ToolResult(
            ConversationsOutput(
                conversations=[
                    ConversationItem(
                        id=item.id,
                        counterpart=item.counterpart.name,
                        last_text=None if item.last_message is None else item.last_message.text,
                        last_at=None if item.last_message is None else item.last_message.at,
                        unread=item.counterpart.unread,
                        pinned=item.pinned,
                    )
                    for item in found
                ]
            )
        )

    async def history(arguments: HistoryArgs, context: ToolContext) -> ToolResult[HistoryOutput]:
        org, user = context.scope.org_id, context.scope.user_id
        if org is None or user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await kind_of(context)
        if kind is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        actor = Actor(context.scope.home, org, user, kind)
        page = await messages.history(
            actor, arguments.conversation_id, MessagePage(limit=arguments.limit)
        )
        return ToolResult(
            HistoryOutput(
                messages=[
                    MessageItem(
                        id=item.id,
                        at=item.at,
                        from_me=item.from_me,
                        sender=item.sender_name,
                        kind=item.kind,
                        text=str(item.body.get("text") or ""),
                    )
                    for item in page.items
                ]
            )
        )

    return (ReadTool(CONVERSATIONS, list_conversations), ReadTool(HISTORY, history))
