"""The text of a voice message or a video note, as Telegram's «→A» shows it (ADR 0099).

The first request transcribes the recording and keeps the text in the message's sealed body,
so the second side and every later read get it without another model call. The model call
is keyed by the message: a retry after a lost answer is not paid twice. No transaction is
open while the file is downloaded, converted or transcribed.
"""

from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

import httpx
from sqlalchemy import select

from gorbusha.core.ai.calls import CallClass, CallContext, CallOrigin, ModelRoute
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import AudioFile, TranscriptionRequest
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.files.contracts.held_objects import HELD_OBJECTS
from gorbusha.features.identity.contracts import CONSENT_READER
from gorbusha.features.messaging.application.conversation_facts import (
    find_conversation,
)
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.message_files import MessageFiles
from gorbusha.features.messaging.application.message_removals import readers_of
from gorbusha.features.messaging.application.message_store import (
    fact_of,
    live_message,
    write_body,
)
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.messaging.infrastructure.records import Message, MessageAttachment
from gorbusha.features.messaging.infrastructure.speech_audio import speech_audio, unreadable

SPOKEN: Final = frozenset({MessageKind.AUDIO.value, MessageKind.VIDEO_NOTE.value})
# Провайдер речи принимает до 25 МиБ; видеокружок на две минуты укладывается с запасом.
MAX_DOWNLOAD: Final = 64 * 1024 * 1024
CALL_DEADLINE: Final = timedelta(seconds=60)


@dataclass(frozen=True, slots=True)
class TranscriptFacts:
    """The recording's text and the language the model heard, if it said."""

    text: str
    language: str | None


@dataclass(frozen=True, slots=True)
class SpeechParts:
    """The AI providers, the speech model and the client that downloads the recording."""

    ai: AiProviders
    route: ModelRoute
    http: httpx.AsyncClient


@dataclass(frozen=True, slots=True)
class _Source:
    held_id: UUID
    content_type: str
    duration: float
    consent: bool


class MessageTranscripts:
    """Transcribes a voice message or a video note once and keeps the text with it."""

    def __init__(self, parts: MessagingParts, files: MessageFiles, speech: SpeechParts) -> None:
        self._parts = parts
        self._files = files
        self._speech = speech

    async def transcribe(
        self, actor: Actor, conversation_id: UUID, message_id: UUID
    ) -> TranscriptFacts:
        """The message's text: kept if made before, otherwise made now and kept."""
        found = await self._source(actor, conversation_id, message_id)
        if isinstance(found, TranscriptFacts):
            return found
        data = await self._download(actor, found.held_id)
        audio, media_type = await speech_audio(data, found.content_type)
        context = CallContext(
            effect_key=f"messaging.transcribe:{message_id}", feature="messaging.transcribe",
            call_class=CallClass.STANDARD, origin=CallOrigin.INTERACTIVE,
            scope=TenancyScope(actor.user_id, actor.org_id),
            cross_border_consent=found.consent, deadline=CALL_DEADLINE,
        )  # fmt: skip
        request = TranscriptionRequest(AudioFile(audio, media_type, found.duration))
        heard = await self._speech.ai.transcribe(context, self._speech.route, request)
        made = TranscriptFacts(heard.text.strip(), heard.language)
        return await self._keep(actor, (conversation_id, message_id), made)

    async def _source(
        self, actor: Actor, conversation_id: UUID, message_id: UUID
    ) -> _Source | TranscriptFacts:
        """The kept text, or what is needed to make it: the file, its type, length, consent."""
        seal = self._parts.seal
        scope = TenancyScope(actor.user_id, actor.org_id)
        async with self._parts.transactions.begin(scope, read_only=True) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            message = await live_message(session, actor, conversation_id, message_id)
            if message.kind not in SPOKEN:
                raise AppError("transcript_unavailable", HTTPStatus.UNPROCESSABLE_ENTITY)
            body = seal.open_body(message.body, message.sealed_body)
            if isinstance(body.get("transcript"), str):
                return _kept(body)
            attachment = (
                await session.execute(
                    select(MessageAttachment.held_object_id, MessageAttachment.content_type)
                    .where(MessageAttachment.message_id == message_id)
                    .order_by(MessageAttachment.position)
                    .limit(1)
                )
            ).first()
            consent = await self._parts.ports.get(CONSENT_READER).cross_border(
                session, actor.user_id
            )
        if attachment is None:
            raise unreadable()
        duration = body.get("duration")
        seconds = float(duration) if isinstance(duration, (int, float)) and duration > 0 else 1.0
        return _Source(attachment[0], attachment[1], seconds, consent)

    async def _download(self, actor: Actor, held_id: UUID) -> bytes:
        """The recording's bytes by its signed link, bounded in size."""
        links = await self._parts.ports.get(HELD_OBJECTS).links(
            TenancyScope(actor.user_id), [held_id]
        )
        link = links.get(held_id)
        if link is None:
            raise unreadable()
        try:
            async with self._speech.http.stream("GET", link.url) as response:
                response.raise_for_status()
                chunks: list[bytes] = []
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_DOWNLOAD:
                        raise AppError("transcript_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)
                    chunks.append(chunk)
        except httpx.HTTPError as error:
            raise AppError("transcript_download_failed", HTTPStatus.BAD_GATEWAY) from error
        return b"".join(chunks)

    async def _keep(
        self, actor: Actor, ids: tuple[UUID, UUID], made: TranscriptFacts
    ) -> TranscriptFacts:
        """Put the text in the body; a text kept meanwhile by the other side wins."""
        conversation_id, message_id = ids
        seal = self._parts.seal
        async with self._parts.transactions.begin(
            TenancyScope(actor.user_id, actor.org_id)
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            message = await session.scalar(
                select(Message)
                .where(Message.id == message_id, Message.conversation_id == conversation_id)
                .with_for_update()
            )
            if message is None or message.deleted_at is not None:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            body = seal.open_body(message.body, message.sealed_body)
            if isinstance(body.get("transcript"), str):
                return _kept(body)
            body["transcript"] = made.text
            if made.language:
                body["transcript_language"] = made.language
            write_body(message, body, seal)
            facts = await fact_of(session, self._parts.ports, seal, actor, message)
            readers = await readers_of(session, row, message_id)
        result = (await self._files.linked(actor, (facts,)))[0]
        await self._parts.topics.updated(readers, conversation_id, result)
        return made


def _kept(body: dict[str, object]) -> TranscriptFacts:
    language = body.get("transcript_language")
    return TranscriptFacts(str(body["transcript"]), language if isinstance(language, str) else None)
