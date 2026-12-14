"""The text of a voice message or a video note (`.../messages/{id}/transcript`, ADR 0099)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.transcripts import MessageTranscripts
from gorbusha.features.messaging.channels.http.access import MessagingAccess, require_member


class TranscriptOut(BaseModel):
    """What the recording says, in the language the model heard."""

    text: str
    language: str | None = None


def build_transcripts_router(
    transcripts: MessageTranscripts, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """Transcribe a voice message or a video note once; later requests read the kept text."""
    router = APIRouter(
        prefix="/v1/conversations/{conversation_id}/messages/{message_id}",
        tags=["messaging"],
    )
    dependency = require_member(transactions, ports)

    @router.post("/transcript")
    async def transcribe(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        message_id: UUID,
    ) -> TranscriptOut:
        """The recording's text: made by the speech model on the first request, then kept."""
        actor = Actor(access.account_id, access.user_id, access.kind)
        facts = await transcripts.transcribe(actor, conversation_id, message_id)
        return TranscriptOut(text=facts.text, language=facts.language)

    return router
