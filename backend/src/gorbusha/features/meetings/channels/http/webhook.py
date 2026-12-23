"""LiveKit's webhook: `POST /v1/livekit/webhook` (meetings plan §3.3, an external route).

LiveKit posts every room, participant, track and egress event here from the plane's network.
A webhook is accepted only when its JWT is signed with the API's secret over the body's
SHA-256 (401 `webhook_rejected` otherwise). A room's events fold into its call at once, and the
call's handover runs as a task; an egress's report moves its recording. A webhook of another
kind, or of a room Gorbusha does not know, is accepted and ignored. A repeat changes nothing.
The answer is the draft's: 200 with `{"ok": true}` (the external contract, A16).
"""

from typing import Annotated, Final

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel

from gorbusha.core.web.body_limit import read_body
from gorbusha.features.meetings.application.calls import Calls
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording import Recordings
from gorbusha.features.meetings.application.video_server import (
    SfuWebhook,
    VideoServer,
    WebhookKind,
)
from gorbusha.features.meetings.infrastructure.meetings_metrics import MeetingsMetrics

# Подпись считается по всему телу, поэтому тело читается до проверки отправителя.
MAX_WEBHOOK_BYTES: Final = 1024 * 1024
# A call records itself for notes as soon as someone is in the room; the room's notes flag
# is the consent switch. Other webhook kinds cannot start a recording.
AUTO_RECORDING = frozenset({WebhookKind.PARTICIPANT_JOINED})


class LiveKitWebhookOut(BaseModel):
    """The event is taken; the call server does not send it again."""

    ok: bool = True


async def record_events(found: FoundRoom, webhook: SfuWebhook, recordings: Recordings) -> None:
    """The recording's part of a room's event: auto-start, channels, a finished egress."""
    if webhook.kind in AUTO_RECORDING:
        await recordings.start_automatically(found, found.room_id)
    if webhook.kind is WebhookKind.TRACK_PUBLISHED:
        await recordings.capture_track(found, webhook)
    if webhook.kind is WebhookKind.TRACK_UNPUBLISHED and webhook.track_sid:
        await recordings.release_track(found, webhook.track_sid)
    if webhook.kind is WebhookKind.PARTICIPANT_LEFT and webhook.identity:
        await recordings.release_participant(found, webhook.identity)
    if webhook.kind is WebhookKind.ROOM_FINISHED:
        await recordings.finish_capture(found)


def build_webhook_router(
    server: VideoServer, handlers: tuple[Calls, Recordings], metrics: MeetingsMetrics
) -> APIRouter:
    """The SFU's webhook."""
    calls, recordings = handlers
    router = APIRouter(prefix="/v1/livekit", tags=["meetings"])

    # 200 с {"ok": true}, как отвечал черновик: внешний контракт держится буквально (A16, D1).
    @router.post("/webhook")
    async def receive_livekit_webhook(
        request: Request, authorization: Annotated[str | None, Header()] = None
    ) -> LiveKitWebhookOut:
        """Accept a signed event of the call server."""
        body = await read_body(request, MAX_WEBHOOK_BYTES)
        webhook = server.verify_webhook(body, authorization)
        metrics.received(webhook.kind)
        await calls.on_webhook(webhook)
        found = await calls.find(webhook.room_name) if webhook.room_name else None
        if found is not None:
            await record_events(found, webhook, recordings)
        if webhook.egress is not None:
            egress_found = await calls.find(webhook.egress.room_name or webhook.room_name)
            if egress_found is not None:
                await recordings.on_report(egress_found, webhook.egress)
        return LiveKitWebhookOut()

    return router
