"""What the turn itself does after a tool that changes its own state or the cabinet page."""

from pydantic import BaseModel

from gorbusha.core.agent_tools.client import DASHBOARD, SQL
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.turn_task import Emitter
from gorbusha.features.agent.domain.core_tools import LOAD_TOOLSET, NAVIGATE
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics


async def follow(
    metrics: ToolMetrics, emitter: Emitter, offer: TurnOffer, name: str, output: BaseModel | None
) -> None:
    """Apply `load_toolset`, send `navigate`, and show dashboard and SQL snapshots."""
    if name == LOAD_TOOLSET and output is not None:
        loaded = str(getattr(output, "loaded", ""))
        if loaded in offer.deferred:
            offer.load(loaded)
            metrics.loaded()
    elif name == NAVIGATE and output is not None:
        path = str(getattr(output, "to", ""))
        await emitter.emit(EventKind.CLIENT_ACTION, {"navigate": {"to": path}})
    elif name in {DASHBOARD, SQL} and output is not None:
        key = "dashboard" if name == DASHBOARD else "sql"
        payload = output.model_dump(mode="json")
        if name == SQL:
            # Строки ответа уже у модели; клиент показывает тот же снимок, не повторяя запрос.
            dumped = output.model_dump(mode="json")
            payload = {"action": dumped["action"], "sql": dumped["sql"]}
            if payload["action"] == "run":
                payload["result"] = {
                    "columns": dumped["columns"],
                    "rows": dumped["rows"],
                    "error": dumped["error"],
                    "ms": dumped["duration_ms"] or 0,
                }
        await emitter.emit(EventKind.CLIENT_ACTION, {key: payload})
