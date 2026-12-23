"""A new task before it is a row: its draft, the print a repeated key compares, its chat source."""

from dataclasses import dataclass, field, replace
from datetime import date
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.tasks.domain.chat_source import ChatOrigin, checked_origin
from gorbusha.features.tasks.domain.recurrence import Recurrence, recurrence_json
from gorbusha.features.tasks.domain.tasks import (
    Assignee,
    CreatedBy,
    Priority,
    TaskRule,
    TaskRuleError,
    TaskStatus,
    checked_assignee,
    checked_description,
    checked_title,
)


@dataclass(frozen=True, slots=True)
class NewTask:
    """A task a person makes by hand — or Leo from a team chat's message, which only the
    server's paths name (`chat`; TK-D13): a workspace's task, made by Leo."""

    title: str
    description: str = ""
    status: TaskStatus = TaskStatus.TODO
    priority: Priority | None = None
    starts_on: date | None = None
    due_on: date | None = None
    recurrence: Recurrence | None = None
    workspace_id: UUID | None = None
    assignee: Assignee = field(default_factory=Assignee)
    project_id: UUID | None = None
    chat: ChatOrigin | None = None
    # Куда на доске поставить задачу; None — первая колонка «к выполнению».
    column_id: UUID | None = None
    # Кто пишет задачу: человек сам или Лео с его одобрения (шаг 8).
    created_by: CreatedBy = CreatedBy.PERSON


class TaskMade(BaseModel):
    """The outcome a repeated `Idempotency-Key` answers with."""

    task_id: UUID


class NewTaskPrint(BaseModel):
    """What a key's request is compared by: every field of the new task."""

    title: str
    description: str
    status: TaskStatus
    priority: Priority | None
    starts_on: date | None
    due_on: date | None
    recurrence: dict[str, object] | None
    workspace_id: UUID | None
    assignee_user_id: UUID | None
    assignee_name: str | None
    project_id: UUID | None


def print_of(draft: NewTask) -> NewTaskPrint:
    """The print of a new task's request."""
    return NewTaskPrint(
        title=draft.title,
        description=draft.description,
        status=draft.status,
        priority=draft.priority,
        starts_on=draft.starts_on,
        due_on=draft.due_on,
        recurrence=recurrence_json(draft.recurrence) if draft.recurrence else None,
        workspace_id=draft.workspace_id,
        assignee_user_id=draft.assignee.user_id,
        assignee_name=draft.assignee.name,
        project_id=draft.project_id,
    )


def checked_draft(draft: NewTask) -> NewTask:
    """The draft with its words trimmed and its assignee fit for its space; a broken rule
    raises."""
    return replace(
        draft,
        title=checked_title(draft.title),
        description=checked_description(draft.description),
        assignee=checked_assignee(draft.workspace_id, draft.assignee),
    )


def chat_of(draft: NewTask) -> ChatOrigin | None:
    """The draft's chat source, checked; only a workspace's task comes from a chat."""
    if draft.chat is None:
        return None
    if draft.workspace_id is None:
        raise TaskRuleError(TaskRule.INVALID)
    return checked_origin(draft.chat)


def chat_columns(chat: ChatOrigin | None) -> dict[str, object]:
    """The task row's columns of its chat source."""
    if chat is None:
        return {}
    return {
        "source_chat_connection_id": chat.connection_id,
        "source_chat_messenger": chat.messenger.value,
        "source_chat_title": chat.chat_title,
        "source_chat_message_url": chat.message_url,
        "source_chat_message_at": chat.message_at,
    }
