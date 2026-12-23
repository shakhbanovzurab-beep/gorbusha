"""What the engine of the `agent` queue's workers works with (AG-D12; agent steps 5a, 6).

The provider port's streaming chat as the engine uses it, the run's stores and its log, the
leases and the fleet, the compiled frame and our saver of it, the context builder and the
routing of tools, the tools' bulkhead and pages, the telemetry, and the stream's pace.
"""

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from typing import Protocol

from gorbusha.core.ai.calls import CallContext, ModelRoute
from gorbusha.core.ai.requests import ChatRequest
from gorbusha.core.ai.results import ChatDelta
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.model_stream import DEFAULT_PACE, Pace
from gorbusha.features.agent.application.run_attachments import AttachmentReader
from gorbusha.features.agent.application.run_context import ContextBuilder
from gorbusha.features.agent.application.run_progress import RunProgressStore
from gorbusha.features.agent.application.run_registry import RunRegistry
from gorbusha.features.agent.application.run_telemetry import RunTelemetry
from gorbusha.features.agent.application.tool_offer import TurnRouting
from gorbusha.features.agent.application.tool_parts import ToolParts
from gorbusha.features.agent.infrastructure.fleet import Fleet
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.thread_lease import ThreadLeases
from gorbusha.features.agent.infrastructure.turn_graph import TurnGraph
from gorbusha.features.agent.infrastructure.turn_saver import TurnSaver


class ModelStreams(Protocol):
    """The provider port's streaming chat, as the engine uses it."""

    def stream_chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> AsyncIterator[ChatDelta]:
        """The model's answer as it is written."""
        ...


@dataclass(frozen=True, slots=True)
class EngineParts:
    """What the engine works with in an agent worker."""

    transactions: Transactions
    ai: ModelStreams
    route: ModelRoute | None
    run_log: RunLog
    leases: ThreadLeases
    fleet: Fleet
    registry: RunRegistry
    outbox: EventOutbox
    graph: TurnGraph
    frames: TurnSaver
    context: ContextBuilder
    routing: TurnRouting
    tools: ToolParts
    telemetry: RunTelemetry
    attachments: AttachmentReader
    progress: RunProgressStore
    pace: Pace = DEFAULT_PACE
    # Порты срезов: судья подсказок в тексте (decisions' `content.injection`), когда привязан.
    ports: PortDirectory | None = None
    # Предел входа модели из настроек: сжатие контекста хода держится ниже него.
    context_tokens: int = 32_000
    # Окна конкретных моделей: маршрут берёт окно основной модели, если оно задано.
    model_context_tokens: Mapping[str, int] = field(default_factory=dict)
    # Закреплённые эндпоинты OpenRouter по моделям (AI_MODEL_PROVIDERS).
    model_providers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
