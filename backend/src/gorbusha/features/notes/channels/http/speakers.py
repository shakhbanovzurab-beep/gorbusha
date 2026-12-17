"""A meeting speaker's own name: `PATCH /v1/notes/{id}/speakers/{idx}`.

An empty or null name clears it back to the numbered voice. Errors: `meeting_not_found`,
`meeting_read_only`, `speaker_name_too_long`.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.notes.application.speakers import Speakers
from gorbusha.features.notes.channels.http.meeting_models import SpeakerOut


class SpeakerNameIn(BaseModel):
    """A speaker's new name; null or an empty string clears it."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str | None, Field(max_length=240)] = None


def build_speakers_router(speakers: Speakers, ports: PortDirectory) -> APIRouter:
    """The speakers of a meeting."""
    router = APIRouter(prefix="/v1/notes", tags=["notes"])
    signed_in = bearer_principal(ports)

    @router.patch("/{meeting_id}/speakers/{speaker_idx}")
    async def rename_speaker(
        principal: Annotated[Principal, Depends(signed_in)],
        meeting_id: UUID,
        speaker_idx: Annotated[int, Path(ge=0)],
        body: SpeakerNameIn,
    ) -> SpeakerOut:
        """Give a speaker their own name, or clear it to the numbered voice."""
        speaker = await speakers.rename(principal, meeting_id, speaker_idx, body.name)
        return SpeakerOut(
            idx=speaker.idx, role=speaker.role, name=speaker.name, talk_ms=speaker.talk_ms
        )

    return router
