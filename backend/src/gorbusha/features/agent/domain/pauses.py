"""A run can pause for an action card or for a clarifying question; one stable token names it."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

CLARIFICATION_PREFIX = "clarification:"


class PauseKind(StrEnum):
    """What a paused run waits for."""

    ACTION = "action"
    CLARIFICATION = "clarification"


@dataclass(frozen=True, slots=True)
class PauseRef:
    """The kind and id of a paused run's wait; its token is stored by the LangGraph frame."""

    kind: PauseKind
    id: UUID

    @property
    def token(self) -> str:
        """The frame's interrupt value; action ids keep the old plain UUID spelling."""
        if self.kind is PauseKind.CLARIFICATION:
            return f"{CLARIFICATION_PREFIX}{self.id}"
        return str(self.id)

    @classmethod
    def of(cls, kind: PauseKind, identifier: UUID) -> PauseRef:
        """A pause of the kind and id."""
        return cls(kind, identifier)

    @classmethod
    def parse(cls, value: str | UUID | PauseRef) -> PauseRef:
        """A pause from a frame value, a plain action UUID or a prefixed clarification token."""
        if isinstance(value, PauseRef):
            return value
        if isinstance(value, UUID):
            return cls(PauseKind.ACTION, value)
        if value.startswith(CLARIFICATION_PREFIX):
            return cls(PauseKind.CLARIFICATION, UUID(value.removeprefix(CLARIFICATION_PREFIX)))
        return cls(PauseKind.ACTION, UUID(value))
