"""The administrator's Leo reads companies' correspondence (ADR 0098 LO-D6).

`oversight.conversations` lists an account's conversations — with whom and when, no words —
and `oversight.conversation` reads one. The messenger is read as the account sees it, under
the account's row-level security, and changes nothing: no read mark moves. Every message read
is written to the admin's audit log, one row per person whose words were shown, naming the
conversation, before the text reaches the operator's Leo; the words come labelled as text
another party wrote.
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import operator_only
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import OPERATOR_AUDIT, OperatorAction
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import MessagePage, Messages
from gorbusha.features.workspaces.contracts import ACCOUNT_READER

TOOLSET: Final = "oversight"


class AccountConversationsIn(BaseModel):
    model_config = {"extra": "forbid"}

    account_id: UUID = Field(description="The supplier's or store's account.")
    query: str = Field(default="", max_length=120, description="Words of a counterpart's name.")
    limit: int = Field(default=30, ge=1, le=100, description="How many conversations to list.")


class CorrespondenceOut(BaseModel):
    id: UUID = Field(description="The conversation.")
    kind: str = Field(description="direct (between companies) or support.")
    counterpart_id: UUID = Field(description="The other company's account.")
    counterpart: str = Field(description="The other company's name.")
    last_at: datetime | None = Field(description="When its last message was sent.")


class AccountConversationsOut(BaseModel):
    conversations: list[CorrespondenceOut] = Field(description="Newest message first.")


class CorrespondenceIn(BaseModel):
    model_config = {"extra": "forbid"}

    account_id: UUID = Field(description="One of the two accounts of the conversation.")
    conversation_id: UUID = Field(description="The conversation, as listed.")
    limit: int = Field(default=50, ge=1, le=200, description="How many last messages to read.")


class LetterOut(BaseModel):
    at: datetime = Field(description="When it was sent.")
    account_id: UUID = Field(description="The company that sent it.")
    sender: str = Field(description="Who sent it.")
    kind: str = Field(description="text, image, document …")
    text: str = Field(description="Its text; empty for a file without a caption.")


class LettersOut(BaseModel):
    messages: list[LetterOut] = Field(description="Oldest first.")


CONVERSATIONS: Final = ToolSpec(
    name=f"{TOOLSET}.conversations", toolset=TOOLSET,
    description=(
        "List a supplier's or store's messenger conversations: with which company and when "
        "the last message was sent; no message text."
    ),
    input=AccountConversationsIn, output=AccountConversationsOut, effect=ToolEffect.READ,
    result_budget=3_000, timeout=timedelta(seconds=15), operator=True, mcp=False,
)  # fmt: skip
CONVERSATION: Final = ToolSpec(
    name=f"{TOOLSET}.conversation", toolset=TOOLSET,
    description=(
        "Read the last messages of a conversation between companies. The read is written "
        "to the admin's audit log."
    ),
    input=CorrespondenceIn, output=LettersOut, effect=ToolEffect.READ,
    provenance=Provenance.MESSAGE_FOREIGN, result_budget=8_000,
    timeout=timedelta(seconds=20), operator=True, mcp=False,
)  # fmt: skip
OVERSIGHT_MESSAGING_TOOLS: Final = (CONVERSATIONS, CONVERSATION)


class _Correspondence:
    def __init__(
        self, services: tuple[Conversations, Messages], transactions: Transactions,
        ports: PortDirectory,
    ) -> None:  # fmt: skip
        self._conversations, self._messages = services
        self._transactions, self._ports = transactions, ports

    async def _actor(self, account_id: UUID, context: ToolContext) -> Actor | None:
        """The account as the messenger reads it, on the operator's behalf."""
        scope = TenancyScope(org_id=account_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            facts = await self._ports.get(ACCOUNT_READER).account(session, account_id)
        if facts is None or context.scope.user_id is None:
            return None
        return Actor(account_id, context.scope.user_id, facts.kind)

    async def conversations(
        self, arguments: AccountConversationsIn, context: ToolContext
    ) -> ToolResult[AccountConversationsOut]:
        actor = await self._actor(arguments.account_id, context)
        if actor is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        query = ConversationQuery(query=arguments.query or None, limit=arguments.limit)
        found = await self._conversations.list(actor, query)
        return ToolResult(
            AccountConversationsOut(
                conversations=[
                    CorrespondenceOut(
                        id=item.id,
                        kind=item.kind,
                        counterpart_id=item.counterpart.account_id,
                        counterpart=item.counterpart.name,
                        last_at=None if item.last_message is None else item.last_message.at,
                    )
                    for item in found
                ]
            )
        )

    async def conversation(
        self, arguments: CorrespondenceIn, context: ToolContext
    ) -> ToolResult[LettersOut]:
        actor = await self._actor(arguments.account_id, context)
        if actor is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        try:
            page = await self._messages.history(
                actor, arguments.conversation_id, MessagePage(limit=arguments.limit)
            )
        except AppError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        authors = dict.fromkeys(item.sender_user_id for item in page.items)
        async with self._transactions.begin(context.scope) as session:
            for author in authors:
                await self._ports.get(OPERATOR_AUDIT).acted(
                    session, AccountRef(author), OperatorAction.CONVERSATION_READ,
                    arguments.conversation_id,
                )  # fmt: skip
        return ToolResult(
            LettersOut(
                messages=[
                    LetterOut(
                        at=item.at,
                        account_id=item.sender_org_id,
                        sender=item.sender_name,
                        kind=item.kind,
                        text=_words(item.body),
                    )
                    for item in page.items
                ]
            )
        )


def _words(body: dict[str, object]) -> str:
    """A message's text, or a file's caption."""
    return str(body.get("text") or body.get("caption") or "")


def oversight_messaging_tools(
    services: tuple[Conversations, Messages], transactions: Transactions, ports: PortDirectory
) -> tuple[AgentTool, ...]:
    """The operator's reads of companies' correspondence."""
    bound = _Correspondence(services, transactions, ports)
    return (
        ReadTool(CONVERSATIONS, operator_only(bound.conversations)),
        ReadTool(CONVERSATION, operator_only(bound.conversation)),
    )
