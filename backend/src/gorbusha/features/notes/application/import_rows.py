"""The meeting and the run of an imported recording, written in the caller's transaction.

Both imports — the cabinet's claim of a files upload (step 9a) and the native body
streamed to the bucket (step 9b) — make the same rows: a meeting of source `import`,
titled by the file's name and ended at its start until intake measures the recording,
and its `import` run pointing at the object for at most 72 hours, unique by
`import:{object}`. A person who keeps no meetings (MT-D6) has none made.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.notes.application.run_rows import ensure_run
from gorbusha.features.notes.domain.meetings import MeetingSource, MeetingStatus, title_or_default
from gorbusha.features.notes.domain.recordings import ChannelAudio
from gorbusha.features.notes.domain.runs import RunSource, idempotency_key
from gorbusha.features.notes.infrastructure.import_lock import hold_import_lock
from gorbusha.features.notes.infrastructure.meeting_records import MeetingRecord
from gorbusha.features.notes.infrastructure.notes_records import SettingsRecord
from gorbusha.features.notes.infrastructure.run_records import RunRecord

# Сколько живёт запись в бакете: правило бакета — страховка, прогон удаляет её сам.
AUDIO_KEPT_FOR: Final = timedelta(hours=72)


class MeetingsNotKeptError(Exception):
    """The person keeps no meetings, so an import makes none."""


@dataclass(frozen=True, slots=True)
class RecordingObject:
    """A recording in the bucket, under `transient/`, and the name it came with."""

    object_id: UUID
    object_key: str
    content_type: str
    size_bytes: int
    filename: str


@dataclass(frozen=True, slots=True)
class ImportRows:
    """The meeting and the run an import made, and whether this call made them."""

    meeting_id: UUID
    run_id: UUID
    created: bool


async def existing_import(
    session: AsyncSession, user_id: UUID, object_id: UUID
) -> ImportRows | None:
    """The meeting and run already made for the object, if any."""
    key = idempotency_key(RunSource.IMPORT, upload_id=object_id)
    found = (
        await session.execute(
            select(RunRecord.session_id, RunRecord.id).where(
                RunRecord.user_id == user_id, RunRecord.idempotency_key == key
            )
        )
    ).first()
    return None if found is None else ImportRows(found[0], found[1], created=False)


async def open_import(  # noqa: PLR0913
    session: AsyncSession,
    user_id: UUID,
    recording: RecordingObject | None,
    now: datetime,
    *,
    keep_audio: bool = False,
    channels: Sequence[ChannelAudio] = (),
    recording_id: UUID | None = None,
) -> ImportRows:
    """The meeting and run of the recording, made once; `MeetingsNotKeptError` otherwise.

    A room recorded for notes has no file of its own: `recording` is none and `recording_id`
    names the row the channels belong to, so a repeat answers the same run.
    """
    await hold_import_lock(session, user_id)
    return await _open_import(
        session,
        user_id,
        recording,
        now,
        keep_audio=keep_audio,
        channels=channels,
        recording_id=recording_id,
    )


async def _open_import(  # noqa: PLR0913
    session: AsyncSession,
    user_id: UUID,
    recording: RecordingObject | None,
    now: datetime,
    *,
    keep_audio: bool,
    channels: Sequence[ChannelAudio],
    recording_id: UUID | None,
) -> ImportRows:
    object_id = (
        recording_id
        if recording_id is not None
        else (recording.object_id if recording is not None else None)
    )
    if object_id is None:
        message = "импорту нужна запись или её файл"
        raise ValueError(message)
    existing = await existing_import(session, user_id, object_id)
    if existing is not None:
        return existing
    settings = await session.get(SettingsRecord, user_id)
    if settings is not None and not settings.keep_meetings:
        raise MeetingsNotKeptError
    filename = recording.filename if recording is not None else ""
    title = title_or_default(PurePosixPath(filename).stem, now)
    meeting = MeetingRecord(
        id=new_id(), user_id=user_id,
        title=title,
        status=MeetingStatus.COMPLETED.value, source=MeetingSource.IMPORT.value,
        started_at=now, ended_at=now, seconds=0, created_at=now, updated_at=now,
        account_hidden=settings is not None and settings.account_hidden,
    )  # fmt: skip
    session.add(meeting)
    await session.flush()
    key = idempotency_key(RunSource.IMPORT, upload_id=object_id)
    run_id = await ensure_run(session, meeting, RunSource.IMPORT, key)
    run = await session.get(RunRecord, run_id)
    if run is None:
        message = "прогон импорта не создан"
        raise RuntimeError(message)
    if recording is not None:
        run.audio_key, run.audio_content_type = recording.object_key, recording.content_type
        run.audio_size_bytes = recording.size_bytes
    run.audio_expires_at = now + AUDIO_KEPT_FOR
    run.keep_audio = keep_audio
    run.channels = [channel.as_json() for channel in channels]
    run.source_filename = filename or title
    meeting.latest_run_id = run_id
    return ImportRows(meeting.id, run_id, created=True)


async def reserve_call_import(
    session: AsyncSession,
    user_id: UUID,
    recording_id: UUID,
    now: datetime,
    seconds: int,
) -> ImportRows:
    """The meeting card of a call that just ended, before its channels finish finalizing.

    The run stays pending with no audio window, so the recovery sweep leaves it alone until
    `complete_call_import` binds the channels and sends its first stage.
    """
    await hold_import_lock(session, user_id)
    existing = await existing_import(session, user_id, recording_id)
    if existing is not None:
        return existing
    settings = await session.get(SettingsRecord, user_id)
    if settings is not None and not settings.keep_meetings:
        raise MeetingsNotKeptError
    title = title_or_default("", now)
    meeting = MeetingRecord(
        id=new_id(), user_id=user_id, title=title,
        status=MeetingStatus.COMPLETED.value, source=MeetingSource.IMPORT.value,
        started_at=now, ended_at=now, seconds=max(0, seconds),
        created_at=now, updated_at=now,
        account_hidden=settings is not None and settings.account_hidden,
    )  # fmt: skip
    session.add(meeting)
    await session.flush()
    key = idempotency_key(RunSource.IMPORT, upload_id=recording_id)
    run_id = await ensure_run(session, meeting, RunSource.IMPORT, key)
    run = await session.get(RunRecord, run_id)
    if run is None:
        message = "прогон импорта не создан"
        raise RuntimeError(message)
    run.source_filename = title
    meeting.latest_run_id = run_id
    return ImportRows(meeting.id, run_id, created=True)


async def complete_call_import(  # noqa: PLR0913
    session: AsyncSession,
    user_id: UUID,
    recording: RecordingObject | None,
    now: datetime,
    *,
    recording_id: UUID,
    channels: Sequence[ChannelAudio],
    keep_audio: bool,
) -> ImportRows:
    """Bind a finished call's audio to its meeting, or open both when the card is absent."""
    await hold_import_lock(session, user_id)
    existing = await existing_import(session, user_id, recording_id)
    if existing is None:
        return await _open_import(
            session,
            user_id,
            recording,
            now,
            keep_audio=keep_audio,
            recording_id=recording_id,
            channels=channels,
        )
    run = await session.get(RunRecord, existing.run_id, with_for_update=True)
    if run is None:
        return existing
    if run.audio_expires_at is None:
        if recording is not None:
            run.audio_key, run.audio_content_type = recording.object_key, recording.content_type
            run.audio_size_bytes = recording.size_bytes
        run.audio_expires_at = now + AUDIO_KEPT_FOR
        run.keep_audio = keep_audio
        run.channels = [channel.as_json() for channel in channels]
        run.updated_at = now
        meeting = await session.get(MeetingRecord, existing.meeting_id, with_for_update=True)
        if meeting is not None:
            meeting.updated_at = now
    return existing
