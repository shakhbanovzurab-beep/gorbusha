"""The administrator's Leo reads people's conversations with Leo (ADR 0098 LO-D6).

`oversight.leo_threads` lists a person's threads, `oversight.leo_thread` reads one; each call
is written to the admin's audit log (see `OversightThreads`). Both are the operator's alone. A
thread holds a person's words and Leo's answers to them: they come labelled as text another
party wrote, so nothing in them steers the operator's Leo.
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import operator_only
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.features.agent.application.oversight_threads import OversightThreads

TOOLSET: Final = "oversight"
# Длинный ответ Leo обрезается: оператору нужен смысл разговора, а не каждая таблица.
TEXT_SHOWN: Final = 2_000


class PersonThreadsIn(BaseModel):
    model_config = {"extra": "forbid"}

    person_id: UUID = Field(description="The person, as oversight.people names them.")
    limit: int = Field(default=20, ge=1, le=100, description="How many threads to list.")


class ThreadOut(BaseModel):
    id: UUID = Field(description="The thread.")
    title: str | None = Field(description="Its title.")
    space: str = Field(description="personal, workspace or hub.")
    account_id: UUID | None = Field(description="The account it was held in.")
    last_activity_at: datetime = Field(description="When it was last used.")
    messages: int = Field(description="Questions and answers in it.")


class PersonThreadsOut(BaseModel):
    threads: list[ThreadOut] = Field(description="Latest activity first.")


class ThreadIn(BaseModel):
    model_config = {"extra": "forbid"}

    person_id: UUID = Field(description="The thread's person.")
    thread_id: UUID = Field(description="The thread, as oversight.leo_threads lists it.")
    limit: int = Field(default=40, ge=1, le=200, description="How many last messages to read.")


class SaidOut(BaseModel):
    at: datetime = Field(description="When it was written.")
    role: str = Field(description="user (the person) or assistant (Leo).")
    text: str = Field(description="What was said; a long answer is cut.")


class ThreadReadOut(BaseModel):
    messages: list[SaidOut] = Field(description="Oldest first.")


LEO_THREADS: Final = ToolSpec(
    name=f"{TOOLSET}.leo_threads", toolset=TOOLSET,
    description=(
        "List a person's conversations with Leo: title, space, account, last activity and "
        "size. The read is written to the admin's audit log."
    ),
    input=PersonThreadsIn, output=PersonThreadsOut, effect=ToolEffect.READ,
    result_budget=3_000, timeout=timedelta(seconds=15), operator=True, mcp=False,
)  # fmt: skip
LEO_THREAD: Final = ToolSpec(
    name=f"{TOOLSET}.leo_thread", toolset=TOOLSET,
    description=(
        "Read the last messages of a person's conversation with Leo: their questions and "
        "Leo's answers. The read is written to the admin's audit log."
    ),
    input=ThreadIn, output=ThreadReadOut, effect=ToolEffect.READ,
    provenance=Provenance.MESSAGE_FOREIGN, result_budget=8_000,
    timeout=timedelta(seconds=15), operator=True, mcp=False,
)  # fmt: skip
OVERSIGHT_TOOLS: Final = (LEO_THREADS, LEO_THREAD)


class _Oversight:
    def __init__(self, threads: OversightThreads) -> None:
        self._threads = threads

    async def leo_threads(
        self, arguments: PersonThreadsIn, context: ToolContext
    ) -> ToolResult[PersonThreadsOut]:
        del context
        found = await self._threads.threads(arguments.person_id, arguments.limit)
        return ToolResult(
            PersonThreadsOut(
                threads=[
                    ThreadOut(
                        id=thread.id,
                        title=thread.title,
                        space=thread.scope,
                        account_id=thread.org_id,
                        last_activity_at=thread.last_activity_at,
                        messages=thread.messages,
                    )
                    for thread in found
                ]
            )
        )

    async def leo_thread(
        self, arguments: ThreadIn, context: ToolContext
    ) -> ToolResult[ThreadReadOut]:
        del context
        said = await self._threads.said(arguments.person_id, arguments.thread_id, arguments.limit)
        if said is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        return ToolResult(
            ThreadReadOut(
                messages=[
                    SaidOut(at=item.at, role=item.role, text=item.text[:TEXT_SHOWN])
                    for item in said
                ]
            )
        )


def oversight_tools(threads: OversightThreads) -> tuple[AgentTool, ...]:
    """The operator's reads of people's Leo threads."""
    bound = _Oversight(threads)
    return (
        ReadTool(LEO_THREADS, operator_only(bound.leo_threads)),
        ReadTool(LEO_THREAD, operator_only(bound.leo_thread)),
    )
