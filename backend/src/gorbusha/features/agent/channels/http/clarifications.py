"""Leo's clarifying questions: read one and answer it inside the same run.

`GET /v1/agent/clarifications/{id}` returns the question, its options and status;
`POST /v1/agent/clarifications/{id}/answer {choices, answer}` records the chosen options and the
person's own words once — several of them when the question allows it — and resumes the paused
run on the `agent` queue, so the model continues the original task with that answer.
Retrying the same answer is idempotent: while the run is paused it hands it over again; the
sweep does the same in the background. Errors use the platform's envelope:
`clarification_not_found` (404), `clarification_not_pending` (409),
`clarification_answer_invalid` (422) and `agent_unavailable` (503, retry the answer).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from gorbusha.features.agent.application.clarifications import Clarifications, card_of
from gorbusha.features.agent.channels.http.callers import Mount
from gorbusha.features.agent.channels.http.clarification_shapes import (
    ClarificationAnswerBody,
    ClarificationOut,
)
from gorbusha.features.identity.contracts import Principal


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
        record = await clarifications.answer(principal, clarification_id, body.person_answer())
        return ClarificationOut.model_validate(card_of(record))

    return router
