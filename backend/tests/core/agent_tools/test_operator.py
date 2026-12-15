"""The platform operator's tools: who gets them and what they may be (ADR 0098 LO-D6).

An operator tool is offered to the operator alone and a person's tool to people alone — of
the core only what pages a result and loads a toolset reaches the operator. An operator tool is
never exposed over MCP, and an operator's write is never one Leo makes by itself: each waits
for a card. Its handler refuses any caller but the operator, whatever offered it.
"""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import BaseModel, ConfigDict

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID, operator_only
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.domain.operator import offered_to


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Answer(BaseModel):
    value: int = 1


READ = ToolSpec(
    name="oversight.probe", toolset="oversight", description="Probe.", input=Ask, output=Answer,
    effect=ToolEffect.READ, operator=True, mcp=False,
)  # fmt: skip
PERSON = replace(READ, name="tasks.probe", toolset="tasks", operator=False, mcp=True)
CORE_PAGE = replace(PERSON, name="core.read_result", toolset="core")


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=5))


def test_an_operator_tool_goes_to_the_operator_and_a_person_s_to_people() -> None:
    offers = {
        (spec.name, operator): offered_to(spec, operator=operator)
        for spec in (READ, PERSON, CORE_PAGE)
        for operator in (True, False)
    }

    assert offers == {
        ("oversight.probe", True): True, ("oversight.probe", False): False,
        ("tasks.probe", True): False, ("tasks.probe", False): True,
        ("core.read_result", True): True, ("core.read_result", False): True,
    }  # fmt: skip


def test_an_operator_tool_is_not_on_mcp_and_its_write_waits_for_a_card() -> None:
    with pytest.raises(ValueError, match="MCP"):
        replace(READ, mcp=True)
    with pytest.raises(ValueError, match="LO-D6"):
        replace(READ, effect=ToolEffect.WRITE, reversibility=Reversibility.REVERSIBLE)

    kept = replace(READ, effect=ToolEffect.WRITE, reversibility=Reversibility.COMPENSABLE)

    assert kept.operator


async def test_the_handler_refuses_anyone_but_the_operator() -> None:
    async def answer(arguments: Ask, context: ToolContext) -> ToolResult[Answer]:
        del arguments, context
        return ToolResult(Answer())

    guarded = operator_only(answer)

    served = await guarded(Ask(), context_of(PLATFORM_OPERATOR_ID))
    refused = await guarded(Ask(), context_of(uuid.uuid4()))

    assert served.output == Answer()
    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.FORBIDDEN
