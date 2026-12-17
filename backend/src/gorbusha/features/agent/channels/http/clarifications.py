"""Leo's clarifying questions: read one and answer it inside the same run.

`GET /v1/agent/clarifications/{id}` returns the question, its options and status;
`POST /v1/agent/clarifications/{id}/answer {answer}` records the answer once and resumes the
paused run on the `agent` queue, so the model continues the original task with that answer.
Errors use the platform's envelope: `clarification_not_found` (404), `clarification_not_pending`
(409) and `clarification_answer_invalid` (422).
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field

from gorbusha.features.agent.application.clarifications import Clarifications, card_of
from gorbusha.features.agent.channels.http.callers import Mount
from gorbusha.features.agent.channels.http.shapes import Out, Strict
from gorbusha.features.agent.domain.clarifications import ANSWER_MAX
from gorbusha.features.identity.contracts import Principal


class ClarificationOut(Out):
    """A clarifying question and its answer."""

    id: UUID
    run_id: UUID
    thread_id: UUID
    question: str
    options: list[str]
    allow_free_text: bool
    status: Literal["proposed", "answered", "expired", "superseded"]
    answer: str | None
    created_at: datetime
    expires_at: datetime
    answered_at: datetime | None


class ClarificationAnswerBody(Strict):
    """The person's answer to the question."""

    answer: str = Field(min_length=1, max_length=ANSWER_MAX)


def build_clarifications_router(clarifications: Clarifications, mount: Mount) -> APIRouter:
    """The routes of the caller's clarifying questions."""
    router = APIRouter(prefix=f"{mount.prefix}/clarifications", tags=list(mount.tags))
    person = Annotated[Principal, Depends(mount.caller)]

    @router.get("/{clarification_id}")
    async def get_clarification(principal: person, clarification_id: UUID) -> ClarificationOut:
        """One of the person's clarifying questions."""
        record = await clarifications.get(principal, clarification_id)
        return ClarificationOut.model_validate(card_of(record))

    @router.post("/{clarification_id}/answer")
    async def answer_clarification(
        principal: person, clarification_id: UUID, body: ClarificationAnswerBody
    ) -> ClarificationOut:
        """Answer the question and resume its run in the same task."""
        record = await clarifications.answer(principal, clarification_id, body.answer)
        return ClarificationOut.model_validate(card_of(record))

    return router
