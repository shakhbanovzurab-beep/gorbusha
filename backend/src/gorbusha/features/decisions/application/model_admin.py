"""The operator's choice of the decisions model (ADR 0069, amended 2026-12-11).

Any pinned model of OpenRouter's decisions list may decide, if at least one of its endpoints
is on OpenRouter's zero-data-retention list now: every call is pinned to those endpoints, so
people's text reaches no endpoint that keeps it (DL-D1). The thresholds stay as calibrated
for `typesafe/jev-1.13`; the screen says so.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from http import HTTPStatus

import structlog

from gorbusha.core.ai.listing import ListedModel, ModelListUnavailableError, OpenRouterModels
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.decisions.infrastructure.model_choice import DecisionModelChoice
from gorbusha.features.decisions.infrastructure.provider_terms import ProviderTerms
from gorbusha.features.decisions.settings import PINNED_MODEL

DECISIONS_OUTPUT = "decisions"
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DecisionModelState:
    """The model in force and whether it may read people's text now."""

    model: str
    zero_retention: bool


def pinned(model: str) -> bool:
    """A concrete snapshot, never an alias or a moving name."""
    return PINNED_MODEL.fullmatch(model) is not None and not model.endswith("latest")


class DecisionModelAdmin:
    """Reads and changes the decisions model behind the admin's session."""

    def __init__(
        self,
        choice: DecisionModelChoice,
        terms: ProviderTerms,
        listing: OpenRouterModels,
        zero_retention_of: Callable[[str], Awaitable[tuple[str, ...] | None]],
    ) -> None:
        self._choice = choice
        self._terms = terms
        self._listing = listing
        # Эндпоинты модели с нулевым хранением; None — OpenRouter не ответил.
        self._zero_retention_of = zero_retention_of

    async def state(self) -> DecisionModelState:
        """The model in force and its zero-retention status as last checked."""
        return DecisionModelState(await self._choice.current(), await self._terms.zero_retention())

    async def models(self) -> Sequence[ListedModel]:
        """OpenRouter's pinned decisions models, by name."""
        listed = await self._listed()
        chosen = (
            model
            for model in listed.values()
            if DECISIONS_OUTPUT in model.output_modalities and pinned(model.id)
        )
        return sorted(chosen, key=lambda model: model.name.lower())

    async def choose(self, model: str) -> DecisionModelState:
        """Put the model in force if it is pinned, listed for decisions and has an endpoint that
        keeps nothing."""
        if not pinned(model):
            raise AppError("decisions_model_not_pinned", HTTPStatus.UNPROCESSABLE_CONTENT)
        listed = (await self._listed()).get(model)
        if listed is None or DECISIONS_OUTPUT not in listed.output_modalities:
            raise AppError("decisions_model_not_listed", HTTPStatus.UNPROCESSABLE_CONTENT)
        endpoints = await self._zero_retention_of(model)
        if endpoints is None:
            raise AppError("openrouter_unreachable", HTTPStatus.SERVICE_UNAVAILABLE)
        await self._terms.record(model, endpoints)
        if not endpoints:
            log.warning(
                "Модель решений отклонена: не все эндпоинты с нулевым хранением", model=model
            )
            raise AppError("decisions_model_not_zdr", HTTPStatus.UNPROCESSABLE_CONTENT)
        await self._choice.choose(model)
        log.info("Оператор сменил модель решений", model=model)
        return await self.state()

    async def _listed(self) -> dict[str, ListedModel]:
        try:
            return dict(await self._listing.listed())
        except ModelListUnavailableError as error:
            raise AppError("openrouter_unreachable", HTTPStatus.SERVICE_UNAVAILABLE) from error
