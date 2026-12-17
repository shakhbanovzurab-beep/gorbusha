"""Correcting a recording's transcript before it becomes lines on Leo's model.

The raw transcript is read from the bucket, sent in small batches — the model sees
its speakers and text — and written back with the text corrected but the timing and
speakers untouched. A batch the model cannot answer keeps its original text; the stage
never loses speech because of the model. The model is studio's platform route of the
`leo` role; `NOTES_ENHANCE_MODEL` stands in only where studio is not bound.
"""

import json
from typing import Any, Final

from pydantic import BaseModel

from gorbusha.core.ai.calls import ModelRoute
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.notes.application.notes_model import NotesModel, Question
from gorbusha.features.notes.application.notes_studio import NotesStudio, leo_model_route
from gorbusha.features.notes.application.pipeline import StageFailedError, StageWork
from gorbusha.features.notes.application.stage_reads import cross_border, present_meeting
from gorbusha.features.notes.infrastructure.media_tools import UNREADABLE
from gorbusha.features.notes.infrastructure.notes_metrics import NotesCall, NotesMetrics
from gorbusha.features.notes.infrastructure.prompts import ENHANCE_INSTRUCTIONS

BATCH: Final = 80


class CorrectedLine(BaseModel):
    """One corrected line, by its index in the batch."""

    index: int
    text: str


class CorrectedAnswer(BaseModel):
    """The model's corrections for one batch."""

    lines: list[CorrectedLine]


class EnhanceStage:
    """Cleans a run's raw transcript in batches, once per run."""

    def __init__(
        self,
        transactions: Transactions,
        collaborators: tuple[PortDirectory, ObjectStorage],
        model: tuple[NotesModel, ModelRoute],
        metrics: NotesMetrics,
    ) -> None:
        self._transactions = transactions
        self._ports, self._storage = collaborators
        self._notes, self._route = model
        self._metrics = metrics

    async def enhance(self, work: StageWork, raw_key: str) -> None:
        """Correct the raw transcript named by the caller; a clean silence leaves it as it is."""
        async with self._transactions.begin(work.scope, read_only=True) as session:
            meeting = await present_meeting(session, work.meeting_id)
            consent = await cross_border(session, self._ports, meeting.user_id)
        if not consent:
            raise StageFailedError("consent_required")
        studio = NotesStudio(route=await leo_model_route(self._ports, self._route))
        raw = await self._read(raw_key)
        # Distinct from the transcribe stage's part numbers so the effect keys never collide.
        chunk_number = 10_000
        for part in raw.get("parts", []):
            segments = part.get("segments", [])
            for start in range(0, len(segments), BATCH):
                chunk = segments[start : start + BATCH]
                answer = await self._notes.ask(
                    work,
                    Question(
                        NotesCall.ENHANCE,
                        chunk_number,
                        ENHANCE_INSTRUCTIONS,
                        json.dumps(
                            {
                                "lines": [
                                    {
                                        "index": index,
                                        "speaker": segment.get("speaker"),
                                        "text": segment.get("text", ""),
                                    }
                                    for index, segment in enumerate(chunk)
                                ]
                            },
                            ensure_ascii=False,
                        ),
                        4096,
                    ),
                    CorrectedAnswer,
                    consent=True,
                    studio=studio,
                )
                if answer is not None:
                    for line in answer.lines:
                        if 0 <= line.index < len(chunk):
                            chunk[line.index]["text"] = line.text
                chunk_number += 1
        body = json.dumps(raw, ensure_ascii=False).encode()
        await self._storage.put(raw_key, body, content_type="application/json")

    async def _read(self, key: str) -> dict[str, Any]:
        async with self._storage.open(key) as stream:
            body = b"".join([chunk async for chunk in stream.chunks(1024 * 1024)])
        try:
            loaded = json.loads(body)
        except ValueError as error:
            raise StageFailedError(UNREADABLE) from error
        if not isinstance(loaded, dict):
            raise StageFailedError(UNREADABLE)
        return loaded
