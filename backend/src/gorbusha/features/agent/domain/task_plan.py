"""A turn's durable task plan, kept outside the model's context (Leo Task Manager).

The plan is server state: the model sets or replaces it with `core.plan`, every later round
receives a compact rendering of the plan as a server note, and the checkpoint persists it
across context compaction, worker segments and restart. Stages carry a status and a short
result so progress survives even when earlier conversation rounds are folded away.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pydantic import JsonValue

STAGE_TITLE_MAX: Final = 200
STAGE_DETAIL_MAX: Final = 600
GOAL_MAX: Final = 500
STAGES_MAX: Final = 30


class PlanStatus(StrEnum):
    """Where one stage of a task stands."""

    PENDING = "pending"
    ACTIVE = "active"
    DONE = "done"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class PlanStage:
    """One stage of a task: its title, status and a short result or note."""

    title: str
    status: PlanStatus = PlanStatus.PENDING
    detail: str = ""

    def line(self, number: int) -> str:
        """How the model reads one stage in the plan note."""
        suffix = f" — {self.detail}" if self.detail else ""
        return f"{number}. [{self.status.value}] {self.title}{suffix}"


@dataclass(frozen=True, slots=True)
class TaskPlan:
    """A durable plan: the goal and its ordered stages with their statuses and results."""

    goal: str
    stages: tuple[PlanStage, ...]

    def summary(self) -> str:
        """The compact text shown to the model in every round."""
        lines = [f"Goal: {self.goal}"]
        lines.extend(stage.line(index) for index, stage in enumerate(self.stages, start=1))
        return "\n".join(lines)

    def fingerprint(self) -> str:
        """A stable digest of the plan, for progress accounting and logs."""
        raw = self.summary().encode()
        return hashlib.sha256(raw).hexdigest()[:16]

    def to_dict(self) -> dict[str, JsonValue]:
        """The plan as the checkpoint stores it."""
        return {
            "goal": self.goal,
            "stages": [
                {"title": stage.title, "status": stage.status.value, "detail": stage.detail}
                for stage in self.stages
            ],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> TaskPlan:
        """Read a plan back from the checkpoint; malformed state is refused."""
        goal = raw.get("goal")
        stages_raw = raw.get("stages")
        if not isinstance(goal, str) or not goal.strip() or len(goal) > GOAL_MAX:
            message = "план хода без цели"
            raise ValueError(message)
        if not isinstance(stages_raw, list) or not 1 <= len(stages_raw) <= STAGES_MAX:
            message = "план хода без этапов"
            raise ValueError(message)
        stages: list[PlanStage] = []
        for item in stages_raw:
            if not isinstance(item, Mapping):
                message = "этап плана хода не объект"
                raise ValueError(message)
            title, status, detail = item.get("title"), item.get("status"), item.get("detail", "")
            if not isinstance(title, str) or not title.strip() or len(title) > STAGE_TITLE_MAX:
                message = "этап плана хода без названия"
                raise ValueError(message)
            if not isinstance(status, str):
                message = "этап плана хода без статуса"
                raise ValueError(message)
            if not isinstance(detail, str) or len(detail) > STAGE_DETAIL_MAX:
                message = "результат этапа плана хода слишком длинный"
                raise ValueError(message)
            stages.append(PlanStage(title.strip(), PlanStatus(status), detail.strip()))
        return cls(goal.strip(), tuple(stages))
