"""Leo's `messages.write_to`: one message to counterparts, a conversation or not (ADR 0098).

A supplier writes to stores and a store to suppliers — one or several at once — whether or not
a conversation exists yet: each recipient's direct conversation is opened as the messenger
opens it, a repeat finding the one that exists. Another company reads the message, so the card
always waits for the person: it names every recipient and shows the text. Each recipient's
message is sent once under the item's key and its own index; a refused recipient does not stop
the others, and the answer says who got it and who did not.
"""

from datetime import timedelta
from typing import Final
from uuid import UUID

import structlog
from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.message_sending import IncomingMessage
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
)

TOOL: Final = "messages.write_to"
NAMES_SHOWN: Final = 10
log = structlog.stdlib.get_logger(__name__)

WRITE_TO_WORDING: Final = PreviewWording(
    key="agent.messages.write_to",
    params=("count", "to", "text"),
    title={
        "en": "Send a message", "ru": "Отправить сообщение", "de": "Nachricht senden",
        "fr": "Envoyer un message", "es": "Enviar un mensaje", "it": "Invia un messaggio",
        "pt-BR": "Enviar uma mensagem", "nl": "Bericht versturen", "tr": "Mesaj gönder",
        "ar": "إرسال رسالة", "hi": "मैसेज भेजें", "id": "Kirim pesan", "ja": "メッセージを送信",
        "ko": "메시지 보내기", "vi": "Gửi tin nhắn", "zh-Hant": "傳送訊息",
    },
    fields=(
        PreviewField("count", {
            "en": "Recipients", "ru": "Получателей", "de": "Empfänger", "fr": "Destinataires",
            "es": "Destinatarios", "it": "Destinatari", "pt-BR": "Destinatários",
            "nl": "Ontvangers", "tr": "Alıcı", "ar": "المستلمون", "hi": "प्राप्तकर्ता",
            "id": "Penerima", "ja": "宛先数", "ko": "받는 사람", "vi": "Người nhận",
            "zh-Hant": "收件者",
        }),
        PreviewField("to", {
            "en": "To", "ru": "Кому", "de": "An", "fr": "À", "es": "Para", "it": "A",
            "pt-BR": "Para", "nl": "Aan", "tr": "Kime", "ar": "إلى", "hi": "किसे",
            "id": "Kepada", "ja": "宛先", "ko": "받는 곳", "vi": "Gửi đến", "zh-Hant": "收件對象",
        }),
    ),
    body="text",
)  # fmt: skip


class WriteTo(BaseModel):
    """Who gets the message, and its text."""

    model_config = {"extra": "forbid"}

    account_ids: list[UUID] = Field(
        min_length=1,
        max_length=50,
        description=(
            "Ids of the stores (for a supplier) or suppliers (for a store) to write to, as "
            "stores.list, catalog.suppliers or messages.conversations name them."
        ),
    )
    text: str = Field(min_length=1, max_length=10_000, description="The message's text.")


class Delivery(BaseModel):
    """What became of one recipient."""

    account_id: UUID = Field(description="The recipient.")
    name: str = Field(description="Its name.")
    conversation_id: UUID | None = Field(description="The conversation it went into.")
    sent: bool = Field(description="Whether the message reached it.")


class WrittenTo(BaseModel):
    """Who got the message."""

    deliveries: list[Delivery] = Field(description="One per recipient, in order.")


WRITE_TO: Final = ToolSpec(
    name=TOOL,
    toolset="messages",
    description=(
        "Send one text message to one or more counterparts in the messenger — stores for a "
        "supplier, suppliers for a store — opening the conversation when there is none yet. "
        "The person approves a card naming every recipient with the text first."
    ),
    input=WriteTo,
    output=WrittenTo,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE,
    invalidates=("messages",),
    result_budget=1_500,
    timeout=timedelta(seconds=60),
    previews=(WRITE_TO_WORDING,),
)


class _WriteTo:
    """The recipients' check and the sends of one bound tool."""

    def __init__(
        self,
        services: tuple[Conversations, Messages, ActionItems],
        transactions: Transactions,
        ports: PortDirectory,
    ) -> None:
        self._conversations, self._messages, self._items = services
        self._transactions = transactions
        self._ports = ports

    async def _actor(self, context: ToolContext) -> Actor | None:
        org, user = context.scope.org_id, context.scope.user_id
        if org is None or user is None:
            return None
        async with self._transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
            facts = await self._ports.get(ACCOUNT_READER).account(session, org)
        return None if facts is None else Actor(org, user, facts.kind)

    async def plan(self, arguments: WriteTo, context: ToolContext) -> PlannedEffect | ToolError:
        """The recipients checked — active accounts of the other side — and frozen by name."""
        actor = await self._actor(context)
        if actor is None or actor.kind not in {AccountKind.STORE, AccountKind.SUPPLIER}:
            return ToolError(ToolErrorCode.FORBIDDEN)
        ids = list(dict.fromkeys(arguments.account_ids))
        reader = self._ports.get(PUBLIC_ACCOUNT_READER)
        recipients: list[JsonValue] = []
        async with self._transactions.begin(context.scope, read_only=True) as session:
            for account_id in ids:
                other = await reader.public_account(session, account_id)
                if other is None or other.status is not AccountStatus.ACTIVE:
                    return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "account_ids"})
                if other.kind is actor.kind:
                    return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "account_ids"})
                recipients.append({"id": str(account_id), "name": other.name})
        data: dict[str, JsonValue] = {"recipients": recipients, "text": arguments.text}
        return PlannedEffect(
            tuple(str(account_id) for account_id in ids), data, org_id=actor.org_id
        )

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        """The recipients and the text."""
        del context
        names = [str(dict(item).get("name")) for item in _recipients(planned)]
        shown = ", ".join(names[:NAMES_SHOWN]) + (" …" if len(names) > NAMES_SHOWN else "")
        return Preview(
            WRITE_TO_WORDING.key,
            {"count": len(names), "to": shown, "text": str(planned.data["text"])},
        )

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[WrittenTo]:
        """The message sent once to each recipient; one refusal does not stop the rest."""
        actor = await self._actor(context)
        if actor is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        recipients = [dict(item) for item in _recipients(planned)]
        text = str(planned.data["text"])
        async with self._transactions.begin(context.scope) as session:

            async def effect() -> WrittenTo:
                return WrittenTo(
                    deliveries=[
                        await self._deliver(actor, recipient, (key, index, text))
                        for index, recipient in enumerate(recipients)
                    ]
                )

            item = (key, TOOL, len(recipients))
            outcome = await self._items.once(session, item, WrittenTo, effect)
        return ToolResult(outcome)

    async def _deliver(
        self, actor: Actor, recipient: dict[str, JsonValue], message: tuple[str, int, str]
    ) -> Delivery:
        key, index, text = message
        account_id, name = UUID(str(recipient["id"])), str(recipient["name"])
        try:
            conversation = await self._conversations.create(actor, account_id)
            await self._messages.send(
                actor,
                conversation.id,
                IncomingMessage(f"{key}:{index}", MessageKind.TEXT, {"text": text}),
            )
        except AppError as error:
            log.info("Сообщение Leo не дошло до получателя", code=error.code)
            return Delivery(account_id=account_id, name=name, conversation_id=None, sent=False)
        return Delivery(
            account_id=account_id, name=name, conversation_id=conversation.id, sent=True
        )


def _recipients(planned: PlannedEffect) -> list[dict[str, JsonValue]]:
    raw = planned.data.get("recipients")
    return [dict(item) for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


def write_to_tool(
    services: tuple[Conversations, Messages, ActionItems],
    transactions: Transactions,
    ports: PortDirectory,
) -> WriteTool[WriteTo, WrittenTo]:
    """The bound message to counterparts of Leo's `messages` toolset."""
    writer = _WriteTo(services, transactions, ports)
    return WriteTool(WRITE_TO, writer.plan, writer.preview, writer.execute)
