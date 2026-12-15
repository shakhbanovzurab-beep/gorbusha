"""Leo at the person's request in Mail: replies, edits, threads, documents, questions.

Every answer is text for the person to use: a reply lands in the composer as a draft and is
never sent by Leo. Calls are interactive and paid by the person who asked.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from http import HTTPStatus
from typing import Any, Final
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.ai.calls import CallOrigin
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.documents.extraction import DocumentReader, ExtractionError
from gorbusha.core.documents.formats import FileKind, sniff
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.mail.application.facts import MailView, SearchFilter
from gorbusha.features.mail.application.leo_style import LeoStyle, style_text
from gorbusha.features.mail.application.reads import MailReads
from gorbusha.features.mail.domain.text import cut, without_quotes
from gorbusha.features.mail.infrastructure import leo_prompts as prompts
from gorbusha.features.mail.infrastructure.leo_model import MailModel, ModelCall
from gorbusha.features.mail.infrastructure.message_records import Attachment, Message

INTERACTIVE: Final = timedelta(seconds=45)
THREAD_TEXT: Final = 3_000
DOCUMENT_BYTES: Final = 15 * 1024 * 1024
DOCUMENT_TEXT: Final = 40_000
ASK_SOURCES: Final = 12


@dataclass(frozen=True, slots=True)
class Question:
    """One interactive question to Leo's model."""

    feature: str
    system: str
    user: str
    schema: tuple[str, dict[str, Any]]
    tokens: int
    temperature: float = 0.2


@dataclass(frozen=True, slots=True)
class Asker:
    """Who asks Leo and in which account."""

    org_id: UUID
    user_id: UUID


class LeoAssist:
    """Leo's answers in Mail."""

    def __init__(
        self,
        transactions: Transactions,
        model: MailModel,
        reads: MailReads,
        style: LeoStyle,
        documents: tuple[ObjectStorage, DocumentReader],
    ) -> None:
        self._transactions = transactions
        self._model = model
        self._reads = reads
        self._style = style
        self._objects, self._documents = documents

    async def reply(self, who: Asker, message_id: UUID, mode: str, language: str | None) -> str:
        """A reply to the message's conversation, in the chosen mode."""
        if mode not in prompts.REPLY_MODES:
            raise AppError("mode_unknown", HTTPStatus.UNPROCESSABLE_CONTENT)
        thread = await self._thread_text(who.org_id, message_id)
        style = (
            style_text(await self._style.profile(who.org_id, who.user_id))
            if mode == "my_style"
            else ""
        )
        target = (
            prompts.LANGUAGE.format(code=language)
            if language
            else ("the language of the latest message of the conversation")
        )
        answer = await self._ask(
            who,
            Question(
                "mail.reply",
                prompts.REPLY_SYSTEM.format(
                    mode=prompts.REPLY_MODES[mode], style=style, language=target
                ),
                prompts.untrusted(thread),
                ("mail_reply", prompts.REPLY_SCHEMA),
                2_000,
                temperature=0.5,
            ),
        )
        return _string(answer, "body")

    async def rewrite(self, who: Asker, text: str, task: str, language: str | None) -> str:
        """The text transformed as asked."""
        if task not in prompts.REWRITE_TASKS:
            raise AppError("task_unknown", HTTPStatus.UNPROCESSABLE_CONTENT)
        if task == "translate" and not language:
            raise AppError("language_required", HTTPStatus.UNPROCESSABLE_CONTENT)
        target = prompts.LANGUAGE.format(code=language) if language else "the language of the text"
        answer = await self._ask(
            who,
            Question(
                "mail.rewrite",
                prompts.REWRITE_SYSTEM.format(task=prompts.REWRITE_TASKS[task], language=target),
                prompts.untrusted(text, "conversation"),
                ("mail_rewrite", prompts.REWRITE_SCHEMA),
                3_000,
                temperature=0.4,
            ),
        )
        return _string(answer, "text")

    async def thread(self, who: Asker, message_id: UUID) -> dict[str, Any]:
        """Summary, agreements, open questions, tasks, facts and conflicts of a conversation."""
        person = await self._model.person(who.org_id, who.user_id)
        text = await self._thread_text(who.org_id, message_id)
        return await self._ask(
            who,
            Question(
                "mail.thread",
                prompts.THREAD_SYSTEM.format(language=_language(person.language)),
                prompts.untrusted(text),
                ("mail_thread", prompts.THREAD_SCHEMA),
                2_500,
            ),
        )

    async def document(self, who: Asker, attachment_id: UUID) -> dict[str, Any]:
        """What an attached document says and whether it needs the person."""
        async with self._transactions.begin(
            TenancyScope(org_id=who.org_id), read_only=True
        ) as session:
            row = await session.scalar(
                select(Attachment).where(
                    Attachment.id == attachment_id, Attachment.org_id == who.org_id
                )
            )
        if row is None:
            raise AppError("attachment_not_found", HTTPStatus.NOT_FOUND)
        if row.size_bytes > DOCUMENT_BYTES:
            raise AppError("document_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        async with self._objects.open(row.object_key) as stream:
            data = b"".join([chunk async for chunk in stream.chunks(1024 * 1024)])
        sniffed = sniff(row.filename, data)
        if sniffed.kind is not FileKind.DOCUMENT or sniffed.document is None:
            raise AppError("document_unreadable", HTTPStatus.UNPROCESSABLE_CONTENT)
        try:
            extracted = await self._documents.text(sniffed.document, data, DOCUMENT_TEXT)
        except ExtractionError as error:
            raise AppError("document_unreadable", HTTPStatus.UNPROCESSABLE_CONTENT) from error
        person = await self._model.person(who.org_id, who.user_id)
        return await self._ask(
            who,
            Question(
                "mail.document",
                prompts.DOCUMENT_SYSTEM.format(language=_language(person.language)),
                prompts.untrusted(f"{row.filename}\n\n{extracted.text}", "file:foreign"),
                ("mail_document", prompts.DOCUMENT_SCHEMA),
                2_000,
            ),
        )

    async def ask(self, who: Asker, question: str) -> dict[str, Any]:
        """An answer to a question over the mailbox, with the messages it relies on."""
        plan = await self._ask(
            who,
            Question(
                "mail.search_plan",
                prompts.PLAN_SYSTEM,
                question,
                ("mail_search_plan", prompts.PLAN_SCHEMA),
                400,
            ),
        )
        terms = [str(item) for item in plan.get("terms", []) if str(item).strip()][:6] or [question]
        found: dict[UUID, Any] = {}
        for term in terms:
            page = await self._reads.page(
                who.org_id,
                SearchFilter(
                    view=MailView.ALL,
                    query=term,
                    sender=_string(plan, "sender") or None,
                    after=_day(plan.get("after")),
                    before=_day(plan.get("before")),
                ),
                None,
                8,
            )
            for item in page.items:
                found.setdefault(item.id, item)
            if len(found) >= ASK_SOURCES:
                break
        if not found:
            return {"answer": "", "sources": []}
        bodies = await self._bodies(who.org_id, list(found)[:ASK_SOURCES])
        person = await self._model.person(who.org_id, who.user_id)
        answer = await self._ask(
            who,
            Question(
                "mail.ask",
                prompts.ANSWER_SYSTEM.format(language=_language(person.language)),
                f"Question: {question}\n\nEmails:\n{prompts.untrusted(bodies)}",
                ("mail_answer", prompts.ANSWER_SCHEMA),
                1_500,
            ),
        )
        known = {str(key) for key in found}
        sources = [item for item in answer.get("sources", []) if str(item) in known]
        return {"answer": _string(answer, "answer"), "sources": sources}

    async def _ask(self, who: Asker, question: Question) -> dict[str, Any]:
        return await self._model.ask(
            ModelCall(
                org_id=who.org_id,
                user_id=who.user_id,
                feature=question.feature,
                origin=CallOrigin.INTERACTIVE,
                system=question.system,
                user=question.user,
                schema_name=question.schema[0],
                schema=question.schema[1],
                max_tokens=question.tokens,
                deadline=INTERACTIVE,
                temperature=question.temperature,
            )
        )

    async def _thread_text(self, org_id: UUID, message_id: UUID) -> str:
        details = await self._reads.thread(org_id, message_id)
        parts = []
        for item in details:
            head = item.summary
            to = ", ".join(a.address for a in head.to)
            body = cut(without_quotes(item.body_text) or item.body_text, THREAD_TEXT)
            parts.append(
                f"--- id {head.id}\nFrom: {head.from_name} <{head.from_address}>\nTo: {to}\n"
                f"Date: {head.sent_at:%Y-%m-%d %H:%M} UTC\nSubject: {head.subject}\n\n{body}"
            )
        return "\n\n".join(parts)

    async def _bodies(self, org_id: UUID, ids: list[UUID]) -> str:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = list(await session.scalars(select(Message).where(Message.id.in_(ids))))
        return "\n\n".join(
            f"--- id {row.id}\nFrom: {row.from_name} <{row.from_address}>\n"
            f"Date: {row.sent_at:%Y-%m-%d}\nSubject: {row.subject}\n\n"
            f"{cut(without_quotes(row.body_text) or row.body_text, 1_500)}"
            for row in rows
        )


def _string(answer: dict[str, Any], key: str) -> str:
    value = answer.get(key)
    return value.strip() if isinstance(value, str) else ""


def _day(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        day = date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def _language(code: str) -> str:
    return prompts.LANGUAGE.format(code=code)
