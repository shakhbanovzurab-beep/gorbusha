"""Leo's durable task plan tool (Task Manager): the plan lives in run state, not context."""

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.features.agent.domain import core_tools as tool_names
from gorbusha.features.agent.domain.task_plan import TaskPlan


class PlanStageIn(BaseModel):
    """One stage of a durable plan."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200, description="Short stage name.")
    status: Literal["pending", "active", "done", "blocked"] = Field(
        default="pending", description="Stage state."
    )
    detail: str = Field(
        default="", max_length=600, description="Short result or note for this stage."
    )


class PlanInput(BaseModel):
    """A full durable plan; calling again replaces it."""

    model_config = ConfigDict(extra="forbid")

    goal: str = Field(min_length=1, max_length=500, description="What the person asked to do.")
    stages: list[PlanStageIn] = Field(
        min_length=1,
        max_length=30,
        description=(
            "Ordered stages with status and a short result; keep them updated as work goes."
        ),
    )


class PlanOutput(BaseModel):
    """The plan the server now keeps for this turn."""

    goal: str = Field(description="The saved goal.")
    stages: list[PlanStageIn] = Field(description="The saved stages.")
    revision: str = Field(description="Stable digest of this plan.")


PLAN: Final = ToolSpec(
    name=tool_names.PLAN,
    toolset=tool_names.COORDINATION,
    description=(
        "Create or replace the durable task plan for this turn (goal, ordered stages, status "
        "pending/active/done/blocked, short result). The server keeps it outside the model's "
        "context, shows it in every round, and preserves it across compaction, segments and "
        "restarts. For multi-step work set it before acting and update it as each stage ends."
    ),
    input=PlanInput,
    output=PlanOutput,
    effect=ToolEffect.READ,
    result_budget=1_500,
    step_detail="goal",
    mcp=False,
)


def plan_tools() -> tuple[AgentTool, ...]:
    """The bound durable plan tool."""

    async def plan(arguments: PlanInput, context: ToolContext) -> ToolResult[PlanOutput]:
        del context
        saved = TaskPlan.from_dict(
            {
                "goal": arguments.goal,
                "stages": [stage.model_dump(mode="json") for stage in arguments.stages],
            }
        )
        stages = [
            PlanStageIn(title=stage.title, status=stage.status.value, detail=stage.detail)
            for stage in saved.stages
        ]
        return ToolResult(PlanOutput(goal=saved.goal, stages=stages, revision=saved.fingerprint()))

    return (ReadTool(PLAN, plan),)
