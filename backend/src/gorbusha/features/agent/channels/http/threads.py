"""Threads and their history: `/v1/agent/threads*` (agent plan §3.3, step 4).

The cabinet lists, creates, renames and deletes a context's threads and reads a thread's history
by cursor. Errors use the platform's envelope: `thread_not_found`, `workspace_not_found`,
`scope_unavailable`, `scope_invalid`, `title_invalid`, `invalid_cursor`, `idempotency_key_reused`,
`validation_error`.
"""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from gorbusha.core.idempotency.http import IdempotencyKeyHeader
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.pagination.page import Page, PageParameters
from gorbusha.features.agent.application.history import History
from gorbusha.features.agent.application.threads import Threads, ThreadView
from gorbusha.features.agent.channels.http.callers import Mount
from gorbusha.features.agent.channels.http.shapes import Out, Strict
from gorbusha.features.agent.channels.http.thread_shapes import MessageOut, message_out
from gorbusha.features.agent.domain.threads import (
    ScopeKind,
    ThreadRuleError,
    ThreadScope,
    check_available,
)
from gorbusha.features.identity.contracts import Principal


class ScopeIn(Strict):
    """The space of a new thread: Personal, or a workspace the person belongs to."""

    kind: ScopeKind
    workspace_id: UUID | None = None


class ThreadCreateBody(Strict):
    """A new thread."""

    scope: ScopeIn


class ThreadPatchBody(Strict):
    """A thread's new title, 1 to 120 characters."""

    title: str


class ScopeOut(Out):
    """The space a thread belongs to."""

    kind: ScopeKind
    workspace_id: UUID | None
    hub_id: UUID | None


class ThreadOut(Out):
    """A thread; `title` is null until its first question names it."""

    id: UUID
    scope: ScopeOut
    title: str | None
    last_activity_at: datetime
    created_at: datetime


def scope_of(kind: ScopeKind, workspace_id: UUID | None) -> ThreadScope:
    """The space a request names: a hub is 422 `scope_unavailable` until hubs; a workspace
    without its id, or Personal with one, is 422 `scope_invalid`."""
    try:
        check_available(kind)
        return ThreadScope(kind, org_id=workspace_id)
    except ThreadRuleError as error:
        raise AppError(error.rule.value, HTTPStatus.UNPROCESSABLE_CONTENT) from error


def thread_out(view: ThreadView) -> ThreadOut:
    """A thread as the cabinet reads it."""
    scope = ScopeOut(kind=view.scope.kind, workspace_id=view.scope.org_id, hub_id=view.scope.hub_id)
    return ThreadOut(
        id=view.id, scope=scope, title=view.title, last_activity_at=view.last_activity_at,
        created_at=view.created_at,
    )  # fmt: skip


def build_threads_router(services: tuple[Threads, History], mount: Mount) -> APIRouter:
    """The routes of the caller's threads and their history."""
    threads, history = services
    router = APIRouter(prefix=f"{mount.prefix}/threads", tags=list(mount.tags))
    person = Annotated[Principal, Depends(mount.caller)]

    @router.get("")
    async def list_threads(
        principal: person,
        page: PageParameters,
        scope: Annotated[ScopeKind, Query(description="The context's space.")],
        workspace_id: Annotated[
            UUID | None, Query(description="The workspace, with `scope=workspace`.")
        ] = None,
    ) -> Page[ThreadOut]:
        """A page of one space's threads, newest activity first."""
        found = await threads.page(principal, scope_of(scope, workspace_id), page)
        return Page(items=[thread_out(view) for view in found.items], next_cursor=found.next_cursor)

    @router.post("", status_code=HTTPStatus.CREATED)
    async def create_thread(
        principal: person, body: ThreadCreateBody, idempotency_key: IdempotencyKeyHeader
    ) -> ThreadOut:
        """A new thread in a space; a retry with the same key answers the same thread."""
        space = scope_of(body.scope.kind, body.scope.workspace_id)
        return thread_out(await threads.create(principal, space, idempotency_key))

    @router.get("/{thread_id}")
    async def get_thread(principal: person, thread_id: UUID) -> ThreadOut:
        """One of the person's threads."""
        return thread_out(await threads.get(principal, thread_id))

    @router.patch("/{thread_id}")
    async def rename_thread(principal: person, thread_id: UUID, body: ThreadPatchBody) -> ThreadOut:
        """Rename a thread."""
        return thread_out(await threads.rename(principal, thread_id, body.title))

    @router.delete("/{thread_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_thread(principal: person, thread_id: UUID) -> Response:
        """Delete a thread with its whole conversation."""
        await threads.delete(principal, thread_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.get("/{thread_id}/messages")
    async def list_messages(
        principal: person, thread_id: UUID, page: PageParameters
    ) -> Page[MessageOut]:
        """A page of the thread's history, newest first."""
        found = await history.page(principal, thread_id, page)
        return Page(
            items=[message_out(view) for view in found.items], next_cursor=found.next_cursor
        )

    return router
