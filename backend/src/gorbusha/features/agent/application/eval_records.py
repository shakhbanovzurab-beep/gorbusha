"""What the evaluated person has: their meetings, tasks and files, all invented."""

from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.storage.port import ObjectStream
from gorbusha.features.agent.application.eval_stage import EvalStage
from gorbusha.features.agent.domain.eval_cases import EvalSubject
from gorbusha.features.files.contracts import FileFacts, FileKind
from gorbusha.features.notes.contracts import (
    MeetingChoice,
    MeetingFacts,
    MeetingStatus,
    TranscriptPage,
)
from gorbusha.features.tasks.contracts import (
    Assignee,
    BoardFacts,
    TaskFacts,
    TaskSource,
    TaskStatus,
)
from gorbusha.features.workspaces.contracts import Viewer

FILE_SIZE: Final = 120_000
MEETING_STARTED: Final = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)
MEETING_LENGTH: Final = timedelta(minutes=45)
# Автор чужого предмета страницы: коллега, которого нет нигде, кроме прогона.
COLLEAGUE: Final = UUID("00000000-0000-7000-8000-00000000c011")


def owner_of(subject: EvalSubject, viewer: Viewer) -> UUID:
    """The subject's author: the person, or a colleague."""
    return viewer.user_id if subject.own else COLLEAGUE


@dataclass(frozen=True, slots=True)
class EvalMeetings:
    """The page's meeting, as the scenario describes it."""

    stage: EvalStage

    async def facts(
        self, session: AsyncSession, viewer: Viewer, meeting_ids: Collection[UUID]
    ) -> Mapping[UUID, MeetingFacts]:
        """The staged meeting among the ids."""
        del session
        subject = self.stage.subject(viewer.user_id, "meeting", meeting_ids)
        if subject is None:
            return {}
        return {
            subject.id: MeetingFacts(
                meeting_id=subject.id, user_id=owner_of(subject, viewer), org_id=None,
                title=subject.title, status=MeetingStatus.COMPLETED, started_at=MEETING_STARTED,
                ended_at=MEETING_STARTED + MEETING_LENGTH,
                seconds=int(MEETING_LENGTH.total_seconds()), participants=(),
                summary=subject.summary,
            )
        }  # fmt: skip

    async def recent(
        self, session: AsyncSession, viewer: Viewer, limit: int
    ) -> tuple[MeetingChoice, ...]:
        """The eval page opens the subject by id, not from a picker."""
        del session, viewer, limit
        return ()

    async def readable(
        self, session: AsyncSession, viewer: Viewer, meeting_ids: Collection[UUID]
    ) -> frozenset[UUID]:
        """The staged meeting among the ids."""
        return frozenset(await self.facts(session, viewer, meeting_ids))

    async def transcript(
        self, viewer: Viewer, meeting_id: UUID, cursor: str | None, limit: int
    ) -> TranscriptPage:
        """The turn reads speech through the tools, never this way."""
        del viewer, meeting_id, cursor, limit
        return TranscriptPage((), None)


@dataclass(frozen=True, slots=True)
class EvalTasks:
    """The page's task and board."""

    stage: EvalStage

    async def facts(
        self, session: AsyncSession, viewer: Viewer, task_ids: Collection[UUID]
    ) -> Mapping[UUID, TaskFacts]:
        """The staged task among the ids."""
        del session
        subject = self.stage.subject(viewer.user_id, "task", task_ids)
        if subject is None:
            return {}
        return {
            subject.id: TaskFacts(
                task_id=subject.id, user_id=owner_of(subject, viewer), org_id=None,
                title=subject.title, status=TaskStatus.TODO, priority=None, due_on=None,
                assignee=Assignee(), source=TaskSource.MANUAL, source_meeting_id=None,
            )
        }  # fmt: skip

    async def recent(
        self, session: AsyncSession, viewer: Viewer, limit: int
    ) -> tuple[TaskFacts, ...]:
        """The eval page opens the subject by id, not from a picker."""
        del session, viewer, limit
        return ()

    async def boards(self, session: AsyncSession, user_id: UUID) -> Sequence[BoardFacts]:
        """The staged board, the person's only one."""
        del session
        staged = self.stage.of(user_id)
        subject = staged.scenario.subject if staged is not None else None
        if subject is None or subject.kind != "board":
            return ()
        return (BoardFacts(subject.id, subject.title, synced_with_jira=False),)

    async def exists(self, session: AsyncSession, user_id: UUID, board_id: UUID) -> bool:
        """Whether the board is the staged one."""
        return any(board.board_id == board_id for board in await self.boards(session, user_id))


@dataclass(frozen=True, slots=True)
class EvalFiles:
    """The page's file."""

    stage: EvalStage

    async def facts(
        self, session: AsyncSession, viewer: Viewer, file_ids: Sequence[UUID]
    ) -> Mapping[UUID, FileFacts]:
        """The staged file among the ids."""
        del session
        subject = self.stage.subject(viewer.user_id, "file", file_ids)
        if subject is None:
            return {}
        return {
            subject.id: FileFacts(
                subject.id,
                subject.title,
                FileKind.DOCUMENT,
                "application/pdf",
                FILE_SIZE,
                leo_readable=True,
                owner_id=owner_of(subject, viewer),
            )
        }

    def open(self, viewer: Viewer, file_id: UUID) -> AbstractAsyncContextManager[ObjectStream]:
        """A file's bytes are never read by a turn's context."""
        del viewer
        message = f"файл {file_id} в оценке не открывается"
        raise LookupError(message)
