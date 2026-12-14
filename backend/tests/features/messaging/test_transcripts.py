"""A voice message or a video note becomes text once and keeps it (ADR 0099)."""

import shutil
import subprocess
import uuid
from pathlib import Path
from typing import cast

import httpx
import pytest

from gorbusha.core.ai.calls import CallContext, ModelRef, ModelRoute, Provider
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import TranscriptionRequest
from gorbusha.core.ai.results import Transcript, Usage
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.message_files import FromUpload, MessageFiles
from gorbusha.features.messaging.application.messages import IncomingMessage, MessagePage
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.application.transcripts import MessageTranscripts, SpeechParts
from gorbusha.features.messaging.contracts.events import MESSAGING_EVENTS
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.harness.run_slot import RunSlot

ROUTE = ModelRoute(ModelRef(Provider.OPENROUTER, "openai/whisper-large-v3-turbo"))


class Speech:
    """The speech model: says what it heard and remembers what it was sent."""

    def __init__(self) -> None:
        self.calls: list[tuple[CallContext, TranscriptionRequest]] = []

    async def transcribe(
        self, context: CallContext, route: ModelRoute, request: TranscriptionRequest
    ) -> Transcript:
        self.calls.append((context, request))
        return Transcript(" Привет, это голосовое. ", (), "ru", route.primary, Usage())


def service(
    messaging: Messaging, files: dict[uuid.UUID, bytes]
) -> tuple[MessageTranscripts, Speech]:
    """The transcripts over the slice's bench, a fake model and the files by their link."""
    speech = Speech()

    def answer(request: httpx.Request) -> httpx.Response:
        held_id = uuid.UUID(request.url.path.rsplit("/", 1)[-1])
        body = files.get(held_id)
        return httpx.Response(200, content=body) if body is not None else httpx.Response(404)

    parts = MessagingParts(
        messaging.db.transactions,
        messaging.ports,
        EventOutbox(EventTypes(MESSAGING_EVENTS)),
        cast("MessageTopics", messaging.topics),
        messaging.seal,
    )
    transcripts = MessageTranscripts(
        parts,
        MessageFiles(messaging.db.transactions, messaging.ports),
        SpeechParts(
            cast("AiProviders", speech),
            ROUTE,
            httpx.AsyncClient(transport=httpx.MockTransport(answer)),
        ),
    )
    return transcripts, speech


async def recorded(
    messaging: Messaging, kind: MessageKind, content_type: str
) -> tuple[Actor, Actor, uuid.UUID, uuid.UUID, uuid.UUID]:
    """A store's voice message or video note to a supplier, held as a file of this type."""
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    store = Actor(store_org, uuid.uuid4(), AccountKind.STORE)
    supplier = Actor(supplier_org, uuid.uuid4(), AccountKind.SUPPLIER)
    conversation = await messaging.conversations.create(store, supplier_org)
    upload = uuid.uuid4()
    messaging.held.add(upload, "voice-message.webm", content_type, 100)
    sent = await messaging.messages.send(
        store,
        conversation.id,
        IncomingMessage("rec-1", kind, {"duration": 3}, attachments=(FromUpload(upload),)),
    )
    return store, supplier, conversation.id, sent.id, upload


async def test_a_voice_message_is_transcribed_once_and_kept_for_both_sides(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation, message, upload = await recorded(
        messaging, MessageKind.AUDIO, "audio/webm;codecs=opus"
    )
    transcripts, speech = service(messaging, {upload: b"webm-bytes"})

    first = await transcripts.transcribe(supplier, conversation, message)
    again = await transcripts.transcribe(store, conversation, message)
    page = await messaging.messages.history(store, conversation, MessagePage())

    assert (first.text, first.language) == ("Привет, это голосовое.", "ru")
    assert again == first
    assert len(speech.calls) == 1
    context, request = speech.calls[0]
    assert context.effect_key == f"messaging.transcribe:{message}"
    assert (request.audio.data, request.audio.media_type) == (b"webm-bytes", "audio/webm")
    assert page.items[0].body["transcript"] == "Привет, это голосовое."
    assert messaging.topics.frames[-1][0] == "updated"


async def test_only_a_recording_has_a_transcript(messaging: Messaging, run_slot: RunSlot) -> None:
    del run_slot
    store, _, conversation, _, _ = await recorded(messaging, MessageKind.AUDIO, "audio/webm")
    text = await messaging.messages.send(
        store, conversation, IncomingMessage("t-1", MessageKind.TEXT, {"text": "Привет"})
    )
    transcripts, _ = service(messaging, {})

    with pytest.raises(AppError) as refused:
        await transcripts.transcribe(store, conversation, text.id)

    assert refused.value.code == "transcript_unavailable"


FFMPEG = shutil.which("ffmpeg")


@pytest.fixture
def video_note(tmp_path: Path) -> bytes:
    """A one-second MP4 with a tone and a black picture, as a browser records a video note."""
    if FFMPEG is None:
        pytest.skip("ffmpeg не установлен")
    note = tmp_path / "note.mp4"
    tone, picture = "sine=frequency=440:duration=1", "color=c=black:s=64x64:d=1"
    subprocess.run(  # noqa: S603 — аргументы задаёт сам тест
        [FFMPEG, "-v", "error", "-f", "lavfi", "-i", tone, "-f", "lavfi", "-i", picture,
         "-shortest", "-c:v", "libx264", "-c:a", "aac", str(note)],
        check=True,
    )  # fmt: skip
    return note.read_bytes()


async def test_a_video_note_sends_only_its_sound(
    messaging: Messaging, run_slot: RunSlot, video_note: bytes
) -> None:
    del run_slot
    store, _, conversation, message, upload = await recorded(
        messaging, MessageKind.VIDEO_NOTE, "video/mp4"
    )
    transcripts, speech = service(messaging, {upload: video_note})

    await transcripts.transcribe(store, conversation, message)

    sent = speech.calls[0][1].audio
    assert sent.media_type == "audio/ogg"
    assert sent.data.startswith(b"OggS")
    assert len(sent.data) < len(video_note)
