"""HTTP shapes of Leo's clarifying questions."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from gorbusha.features.agent.channels.http.shapes import Out, Strict
from gorbusha.features.agent.domain.clarifications import (
    ANSWER_MAX,
    OPTION_MAX,
    OPTIONS_MAX,
    PersonAnswer,
)


class ClarificationOut(Out):
    """A clarifying question and its answer."""

    id: UUID
    run_id: UUID
    thread_id: UUID
    question: str
    options: list[str]
    allow_free_text: bool
    allow_multiple: bool
    status: Literal["proposed", "answered", "expired", "superseded"]
    answer: str | None
    created_at: datetime
    expires_at: datetime
    answered_at: datetime | None


class ClarificationAnswerBody(Strict):
    """The person's answer: chosen options, their own words, or both when several fit."""

    answer: str | None = Field(default=None, min_length=1, max_length=ANSWER_MAX)
    choices: list[Annotated[str, Field(min_length=1, max_length=OPTION_MAX)]] = Field(
        default=[], max_length=OPTIONS_MAX
    )

    def person_answer(self) -> PersonAnswer:
        """The answer as the service takes it."""
        return PersonAnswer(tuple(self.choices), self.answer or "")
