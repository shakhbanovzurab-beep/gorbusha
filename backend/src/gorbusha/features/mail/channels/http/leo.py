"""Leo in Mail: «Waiting for you», readings, replies, edits, analysis and questions (ADR 0100).

A refusal of Leo's model (no consent, no model, no tokens) answers 409 `leo_<reason>`, so the
cabinet can say what the person can do about it; nothing is faked.
"""

from collections.abc import AsyncIterable, Awaitable, Callable
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.leo_assist import Asker
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.channels.http.access import MailAccess, require_mail
from gorbusha.features.mail.channels.http.schemas import (
    MailAnswerOut,
    MailAskBody,
    MailAttentionBody,
    MailReadingOut,
    MailReplyBody,
    MailRewriteBody,
    MailTextOut,
    MailWaitingOut,
    reading_out,
    waiting_out,
)


def build_leo_router(
    mail: MailServices, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """Leo's routes of the mailbox and its live stream."""
    router = APIRouter(prefix="/v1/mail", tags=["mail"])
    access = require_mail(transactions, ports)

    @router.get("/waiting")
    async def list_waiting(who: Annotated[MailAccess, Depends(access)]) -> list[MailWaitingOut]:
        """The messages that need the person, most urgent first."""
        return [waiting_out(item) for item in await mail.waiting.waiting(who.account_id)]

    @router.get("/messages/{message_id}/reading")
    async def read_reading(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID
    ) -> MailReadingOut:
        """Leo's reading of a message; 404 while there is none."""
        found = await mail.waiting.reading(who.account_id, message_id)
        if found is None:
            raise AppError("reading_not_found", HTTPStatus.NOT_FOUND)
        return reading_out(found)

    @router.post("/messages/{message_id}/reading")
    async def request_reading(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID
    ) -> MailReadingOut:
        """Read a message now, for one Leo skipped."""
        await mail.reading.read(who.account_id, message_id)
        found = await mail.waiting.reading(who.account_id, message_id)
        if found is None:
            raise AppError("reading_not_found", HTTPStatus.NOT_FOUND)
        return reading_out(found)

    @router.post("/messages/{message_id}/attention")
    async def handle_attention(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID, body: MailAttentionBody
    ) -> MailReadingOut:
        """Done, undo, snooze, dismiss from «Waiting for you», or confirm it belongs there."""
        facts = await mail.waiting.act(who.account_id, message_id, body.action, body.until)
        await mail.topics.publish(
            who.account_id, {"type": "mail.attention", "message_id": str(message_id)}
        )
        return reading_out(facts)

    _assist(router, mail, access)
    return router


def _assist(
    router: APIRouter, mail: MailServices, access: Callable[..., Awaitable[MailAccess]]
) -> None:
    @router.post("/messages/{message_id}/reply")
    async def draft_reply(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID, body: MailReplyBody
    ) -> MailTextOut:
        """A reply for the person to review in the composer; Leo never sends it."""
        text = await mail.assist.reply(_asker(who), message_id, body.mode, body.language)
        return MailTextOut(text=text)

    @router.post("/assist/rewrite")
    async def rewrite_text(
        who: Annotated[MailAccess, Depends(access)], body: MailRewriteBody
    ) -> MailTextOut:
        """The composer's selected text rewritten as asked."""
        text = await mail.assist.rewrite(_asker(who), body.text, body.task, body.language)
        return MailTextOut(text=text)

    @router.post("/messages/{message_id}/analysis")
    async def analyse_thread(
        who: Annotated[MailAccess, Depends(access)], message_id: UUID
    ) -> dict[str, Any]:
        """Summary, agreements, open questions, tasks, facts and conflicts of the thread."""
        return await mail.assist.thread(_asker(who), message_id)

    @router.post("/attachments/{attachment_id}/analysis")
    async def analyse_document(
        who: Annotated[MailAccess, Depends(access)], attachment_id: UUID
    ) -> dict[str, Any]:
        """What an attached document says and whether it needs the person."""
        return await mail.assist.document(_asker(who), attachment_id)

    @router.post("/ask")
    async def ask_leo(
        who: Annotated[MailAccess, Depends(access)], body: MailAskBody
    ) -> MailAnswerOut:
        """An answer over the mailbox by meaning, with the messages it relies on."""
        found = await mail.assist.ask(_asker(who), body.question)
        return MailAnswerOut(
            answer=str(found["answer"]), sources=[str(item) for item in found["sources"]]
        )

    @router.get("/events", response_class=EventSourceResponse)
    async def events(who: Annotated[MailAccess, Depends(access)]) -> AsyncIterable[ServerSentEvent]:
        """The account's mail frames as they happen, with a comment every 20 s."""
        async for frame in mail.topics.stream(who.account_id):
            if frame is None:
                yield ServerSentEvent(comment="ping")
            else:
                yield ServerSentEvent(data=frame, event=str(frame.get("type", "mail")))


def _asker(who: MailAccess) -> Asker:
    return Asker(who.account_id, who.user_id)
