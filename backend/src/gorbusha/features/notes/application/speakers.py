"""A speaker's own name on a meeting, given by whoever may manage the meeting.

A voice is numbered by the meeting's speakers; a person may name it once and every line of
that voice shows the name. A voice without a speaker row (a live meeting before its
recording) gets one on its first rename. An empty name clears it back to the numbered voice.
Changes are written in the meeting's own scope. Errors: `meeting_not_found`,
`meeting_read_only`, `speaker_name_too_long`.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.notes.application.library import MeetingReadOnlyError
from gorbusha.features.notes.application.visibility import meeting_for, meeting_scope
from gorbusha.features.notes.domain.library import LibraryRuleError, Speaker, speaker_name
from gorbusha.features.notes.infrastructure.meeting_records import SpeakerRecord
from gorbusha.features.workspaces.contracts import ACCESS_POLICY


class Speakers:
    """Renames a meeting's speakers."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._clock = clock

    async def rename(
        self, principal: Principal, meeting_id: UUID, speaker_idx: int, raw_name: str | None
    ) -> Speaker:
        """The speaker with the new name, or their numbered voice when the name is cleared."""
        try:
            name = speaker_name(raw_name)
        except LibraryRuleError as error:
            raise AppError(error.code, HTTPStatus.UNPROCESSABLE_ENTITY) from error
        policy = self._ports.get(ACCESS_POLICY)
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            scope = await meeting_scope(session, policy, principal.scope(), meeting_id)
        async with self._transactions.begin(scope) as session:
            meeting, manageable = await meeting_for(
                session, policy, principal.user_id, meeting_id, lock=True
            )
            if not manageable:
                raise MeetingReadOnlyError
            speakers = list(
                await session.scalars(
                    select(SpeakerRecord).where(SpeakerRecord.session_id == meeting.id)
                )
            )
            speaker = next((item for item in speakers if item.idx == speaker_idx), None)
            if speaker is None:
                if not speakers and speaker_idx != 0:
                    speakers.append(
                        SpeakerRecord(
                            id=new_id(),
                            session_id=meeting.id,
                            user_id=meeting.user_id,
                            org_id=meeting.org_id,
                            idx=0,
                            role="owner",
                            talk_ms=0,
                        )
                    )
                speaker = SpeakerRecord(
                    id=new_id(),
                    session_id=meeting.id,
                    user_id=meeting.user_id,
                    org_id=meeting.org_id,
                    idx=speaker_idx,
                    role="owner" if speaker_idx == 0 else "numbered",
                    talk_ms=0,
                )
                speakers.append(speaker)
                session.add(speaker)
            speaker.name = name
            meeting.updated_at = self._clock()
            return Speaker(speaker.idx, speaker.role, speaker.talk_ms, speaker.name)
