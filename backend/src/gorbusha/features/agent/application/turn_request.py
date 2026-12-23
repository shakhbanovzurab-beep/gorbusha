"""What a person asked of Leo in one turn, and the print that tells a repeat from a reused key."""

from dataclasses import dataclass, field
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.agent.application.surface_digest import Subject
from gorbusha.features.agent.domain.threads import TurnKind


@dataclass(frozen=True, slots=True)
class Page:
    """The cabinet page the person is on and what it shows."""

    path: str | None
    subject: Subject | None


@dataclass(frozen=True, slots=True)
class Replacement:
    """A new question, or the thread's last one answered again (regenerate) or rewritten (edit)."""

    kind: TurnKind
    question_id: UUID | None


@dataclass(frozen=True, slots=True)
class TurnRequest:
    """What the person sent: the question, the interface's language, whether it supersedes
    the answer still being written, the page they are on, and the question it answers again."""

    text: str
    locale: str | None
    supersede: bool
    page: Page = field(default_factory=lambda: Page(None, None))
    again: Replacement = field(default_factory=lambda: Replacement(TurnKind.NEW, None))
    # Готовые загрузки `leo_attachment` нового вопроса.
    attachments: tuple[UUID, ...] = ()
    # Человек попросил подумать дольше: модель ответа рассуждает в полную силу.
    think_longer: bool = False


class TurnPrint(BaseModel):
    """What a turn asked: the same key with another question is a reused key."""

    thread_id: UUID
    question: str
    kind: TurnKind
    question_id: UUID | None
    attachments: list[UUID] = []
