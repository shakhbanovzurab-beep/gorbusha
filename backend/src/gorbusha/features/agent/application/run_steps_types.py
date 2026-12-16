"""The state one run's steps work with: the turn, model, times, text buffer and work."""

from dataclasses import dataclass

from gorbusha.core.ai.calls import ModelRoute
from gorbusha.features.agent.application.model_stream import AnswerBuffer
from gorbusha.features.agent.application.run_telemetry import TurnTimes
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.turn_task import RunEmitter, TurnPayload


@dataclass(frozen=True, slots=True)
class RunState:
    """One run as its steps see it: the turn, its model, its times, its text and its work."""

    payload: TurnPayload
    # None — модель не задана: движок кончает такой ход, не доходя до шагов.
    route: ModelRoute | None
    times: TurnTimes
    buffer: AnswerBuffer
    work: RunWork
    emitter: RunEmitter
