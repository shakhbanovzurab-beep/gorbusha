"""HTTP shapes of Leo's clarifying questions."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from gorbusha.features.agent.channels.http.shapes import Out, Strict
from gorbusha.features.agent.domain.clarifications import ANSWER_MAX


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
