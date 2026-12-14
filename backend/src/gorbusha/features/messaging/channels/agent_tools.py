"""Leo's `messages` toolset: the account's conversations and their history (G4.2).

Two reads over the account's messenger: the conversation list and one conversation's
messages. The account comes from the thread; the person's rows keep their access checks.
"""

from dataclasses import dataclass
from typing import cast
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import (
    IncomingMessage,
    MessagePage,
    Messages,
)
from gorbusha.features.messaging.channels import agent_previews as words
from gorbusha.features.messaging.channels.agent_specs import (
    CONVERSATIONS,
    DELETE_MESSAGES,
    EDIT_MESSAGE,
    HISTORY,
    SEND,
    ConversationItem,
    ConversationsArgs,
    ConversationsOutput,
    DeleteMessages,
    EditMessage,
    HistoryArgs,
    HistoryOutput,
    MessageItem,
    MessageWritten,
    SendMessage,
)
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind


async def _kind(transactions: Transactions, ports: PortDirectory, org: UUID) -> AccountKind | None:
    async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


@dataclass(frozen=True, slots=True)
class _Messaging:
    """The messenger services one bound toolset shares."""

    conversations: Conversations
    messages: Messages
    transactions: Transactions
    ports: PortDirectory
    items: ActionItems


async def _account_of(context: ToolContext, messenger: _Messaging) -> AccountKind | None:
    """The account's side of the market, or None when the thread names no account."""
    org = context.scope.org_id
    if org is None:
        return None
    return await _kind(messenger.transactions, messenger.ports, org)


async def _actor_of(context: ToolContext, messenger: _Messaging) -> Actor | None:
    """The person acting in the thread's account, or None when the thread names none."""
    org, user = context.scope.org_id, context.scope.user_id
    if org is None or user is None:
        return None
    kind = await _account_of(context, messenger)
    return None if kind is None else Actor(org, user, kind)


async def _list_conversations(
    arguments: ConversationsArgs, context: ToolContext, messenger: _Messaging
) -> ToolResult[ConversationsOutput]:
    """The account's conversations, newest first."""
    org, user = context.scope.org_id, context.scope.user_id
    if org is None or user is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    kind = await _account_of(context, messenger)
    if kind is None:
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)
    actor = Actor(org, user, kind)
    found = await messenger.conversations.list(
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


async def _history(
    arguments: HistoryArgs, context: ToolContext, messenger: _Messaging
) -> ToolResult[HistoryOutput]:
    """The newest messages of one conversation, oldest first."""
    org, user = context.scope.org_id, context.scope.user_id
    if org is None or user is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    kind = await _account_of(context, messenger)
    if kind is None:
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)
    actor = Actor(org, user, kind)
    page = await messenger.messages.history(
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


async def _plan(
    arguments: SendMessage | EditMessage | DeleteMessages,
    context: ToolContext,
    messenger: _Messaging,
) -> PlannedEffect | ToolError:
    """The send, edit or delete frozen with its conversation and targets."""
    actor = await _actor_of(context, messenger)
    if actor is None:
        return ToolError(ToolErrorCode.FORBIDDEN)
    conversation_id = arguments.conversation_id
    try:
        found = await messenger.conversations.get(actor, conversation_id)
    except AppError:
        return ToolError(ToolErrorCode.NOT_FOUND)
    if isinstance(arguments, DeleteMessages):
        action, text, ids = "delete", None, [str(item) for item in arguments.message_ids]
        count = len(ids)
    elif isinstance(arguments, EditMessage):
        action, text, ids, count = "edit", arguments.text, [str(arguments.message_id)], 1
    else:
        action, text, ids, count = "send", arguments.text, [], 1
    data: dict[str, JsonValue] = {
        "action": action,
        "conversation_id": str(conversation_id),
        "conversation": found.counterpart.name,
        "count": count,
        "text": text,
        "ids": cast(JsonValue, ids),
    }
    targets = tuple(ids) or (str(conversation_id),)
    return PlannedEffect(targets, data, org_id=context.scope.org_id)


async def _preview(planned: PlannedEffect, context: ToolContext) -> Preview:
    """The action, conversation, count and text shown on the approval card."""
    del context
    data = dict(planned.data)
    raw_text = data.get("text")
    return Preview(
        words.MESSAGE.key,
        {
            "action": str(data.get("action")),
            "conversation": str(data.get("conversation")),
            "count": int(str(data.get("count") or 1)),
            "text": raw_text if isinstance(raw_text, str) else None,
        },
    )


async def _execute(
    planned: PlannedEffect, context: ToolContext, key: str, messenger: _Messaging
) -> ToolResult[MessageWritten]:
    """The planned send, edit or delete applied once for the item's key."""
    actor = await _actor_of(context, messenger)
    if actor is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    data = dict(planned.data)
    conversation_id = UUID(str(data["conversation_id"]))
    action = str(data["action"])
    text = str(data.get("text") or "")
    raw_ids = data.get("ids")
    ids = [UUID(str(item)) for item in raw_ids] if isinstance(raw_ids, list) else []

    async with messenger.transactions.begin(context.scope) as session:

        async def effect() -> MessageWritten:
            if action == "send":
                made = await messenger.messages.send(
                    actor,
                    conversation_id,
                    IncomingMessage(key, MessageKind.TEXT, {"text": text}),
                )
                return MessageWritten(
                    message_ids=[made.id], conversation_id=conversation_id, text=text
                )
            if action == "edit":
                changed = await messenger.messages.edit(actor, conversation_id, ids[0], text)
                return MessageWritten(
                    message_ids=[changed.id], conversation_id=conversation_id, text=text
                )
            await messenger.messages.delete(actor, conversation_id, ids)
            return MessageWritten(message_ids=ids, conversation_id=conversation_id, text=None)

        outcome = await messenger.items.once(
            session,
            (key, f"messages.{action}", max(len(ids), 1)),
            MessageWritten,
            effect,
        )
    return ToolResult(outcome)


def _messaging_reads(messenger: _Messaging) -> tuple[AgentTool, ...]:
    """The conversation list and one conversation's history."""

    async def list_conversations(
        arguments: ConversationsArgs, context: ToolContext
    ) -> ToolResult[ConversationsOutput]:
        return await _list_conversations(arguments, context, messenger)

    async def history(arguments: HistoryArgs, context: ToolContext) -> ToolResult[HistoryOutput]:
        return await _history(arguments, context, messenger)

    return (ReadTool(CONVERSATIONS, list_conversations), ReadTool(HISTORY, history))


def _messaging_writes(messenger: _Messaging) -> tuple[AgentTool, ...]:
    """The send, edit and delete writes sharing one plan and preview."""

    async def plan(
        arguments: SendMessage | EditMessage | DeleteMessages, context: ToolContext
    ) -> PlannedEffect | ToolError:
        return await _plan(arguments, context, messenger)

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[MessageWritten]:
        return await _execute(planned, context, key, messenger)

    return (
        WriteTool(SEND, plan, _preview, execute),
        WriteTool(EDIT_MESSAGE, plan, _preview, execute),
        WriteTool(DELETE_MESSAGES, plan, _preview, execute),
    )


def messaging_tools(
    conversations: Conversations,
    messages: Messages,
    ports: PortDirectory,
    transactions: Transactions,
    items: ActionItems,
) -> tuple[AgentTool, ...]:
    """The bound reads and writes of Leo's `messages` toolset."""
    messenger = _Messaging(
        conversations=conversations,
        messages=messages,
        transactions=transactions,
        ports=ports,
        items=items,
    )
    return (*_messaging_reads(messenger), *_messaging_writes(messenger))
