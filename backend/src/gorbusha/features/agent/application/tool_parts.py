"""What every round of tool calls works with, built once per process."""

import asyncio
from dataclasses import dataclass

from opentelemetry.trace import Tracer

from gorbusha.features.agent.application.action_proposal import ActionProposer
from gorbusha.features.agent.application.clarifications import Clarifications
from gorbusha.features.agent.application.result_pages import ResultPages
from gorbusha.features.agent.application.run_sources import RunSources
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics


@dataclass(frozen=True, slots=True)
class ToolParts:
    """What a round works with: kept results, the run's sources, the bulkhead, numbers and
    spans, and the proposer of writes."""

    pages: ResultPages
    sources: RunSources
    bulkhead: asyncio.Semaphore
    metrics: ToolMetrics
    tracer: Tracer
    proposer: ActionProposer
    clarifications: Clarifications
