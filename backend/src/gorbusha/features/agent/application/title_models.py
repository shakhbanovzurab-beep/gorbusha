"""The models that name a thread: Leo's own, then the utility model as its reserve.

A title is written by the model that answers the person: their choice in Settings > Leo, else
the operator's default of the `leo` role, resolved by the same studio route as a turn
(`turn_route.py`) each time a thread is named — so a changed model names the next thread with
no setting of its own. The operator's threads, and an environment without the role's default,
follow the standard route, as their turns do. The utility model is asked only when Leo's cannot
be: the person's tokens are spent, billing cannot be read, or its answer gave no title.
"""

from dataclasses import dataclass, replace

import structlog

from gorbusha.core.ai.calls import CallClass, ModelRoute
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.after_turn import ThreadTask
from gorbusha.features.agent.application.preferences import preferences_of
from gorbusha.features.agent.application.turn_route import (
    call_class_of,
    leo_route,
    turn_model_route,
)
from gorbusha.features.agent.domain.operator import is_operator
from gorbusha.features.agent.infrastructure.person_records import AgentSettingsRecord
from gorbusha.features.identity.contracts import Principal

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ModelCall:
    """A model to ask and what the call is counted as."""

    route: ModelRoute
    call_class: CallClass = CallClass.STANDARD


class TitleModels:
    """Resolves who names a person's thread."""

    def __init__(
        self,
        parts: tuple[PortDirectory, Transactions],
        *,
        standard: ModelRoute | None,
        utility: ModelRoute | None,
    ) -> None:
        self._parts = parts
        self._standard, self._utility = standard, utility

    async def calls(self, task: ThreadTask) -> tuple[ModelCall, ...]:
        """The models in the order they are asked, each once."""
        leo = await self._leo(task)
        reserve = None if self._utility is None else ModelCall(self._utility)
        if leo is None or reserve is None:
            return tuple(call for call in (leo, reserve) if call is not None)
        if leo.route.primary == reserve.route.primary:
            return (leo,)
        return (leo, reserve)

    async def _leo(self, task: ThreadTask) -> ModelCall | None:
        """The model Leo answers the person with now, or None while it may not be asked."""
        if task.user_id is None:
            return None
        if is_operator(task.user_id):
            return self._counted(self._standard, CallClass.STANDARD)
        ports, transactions = self._parts
        principal = Principal(task.user_id, token_version=0)
        async with transactions.begin(principal.scope(), read_only=True) as session:
            stored = await session.get(AgentSettingsRecord, task.user_id)
        chosen = preferences_of(stored).leo_model
        try:
            route, _ = await leo_route(
                (ports, transactions), principal, chosen, pictures=False, legacy=True
            )
        except AppError as error:
            log.info("Название треда даст служебная модель: модель Leo недоступна", code=error.code)
            return None
        return self._counted(turn_model_route(route, self._standard), call_class_of(route))

    @staticmethod
    def _counted(route: ModelRoute | None, call_class: CallClass) -> ModelCall | None:
        """The call without the route's own reasoning: a title is written without thinking."""
        return None if route is None else ModelCall(replace(route, reasoning=None), call_class)
