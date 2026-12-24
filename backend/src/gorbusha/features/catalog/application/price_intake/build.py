"""Composition of the price intake: one factory per process, one pipeline per file.

A pipeline holds one file's budget of model rows, so every file gets a fresh one. The model
is the operator's `price_import` role; while that role has no default the settings' models
answer, and with the model switched off the intake is the deterministic reader alone.
"""

from collections.abc import Sequence

import structlog

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.cache.port import Cache
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.price_intake.pipeline import PriceIntakePipeline
from gorbusha.features.catalog.infrastructure.price_intake.cache import IntakeCache
from gorbusha.features.catalog.infrastructure.price_intake.commerceml import CommerceMlReader
from gorbusha.features.catalog.infrastructure.price_intake.files import PriceFileReader
from gorbusha.features.catalog.infrastructure.price_intake.llm import (
    CallLimits,
    PlatformModelClient,
)
from gorbusha.features.catalog.infrastructure.price_intake.mapping import LlmSheetMapper
from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings
from gorbusha.features.catalog.infrastructure.price_intake.text import LlmTextExtractor
from gorbusha.features.studio.contracts import MODEL_ROUTES, ModelRole, ModelRoleUnconfiguredError

log = structlog.stdlib.get_logger(__name__)


class PriceIntake:
    """Builds the pipeline that reads one uploaded price list."""

    def __init__(
        self,
        ai: AiProviders | None,
        cache: Cache | None,
        ports: PortDirectory | None,
        settings: PriceParserSettings | None = None,
    ) -> None:
        self._ai = ai
        self._cache = IntakeCache(cache)
        self._ports = ports
        self._settings = settings or PriceParserSettings()
        self._reader = PriceFileReader(DocumentReader())
        self._exports = CommerceMlReader()

    def pipeline(self) -> PriceIntakePipeline:
        """A pipeline for one file, with the model when the deployment has one."""
        settings = self._settings
        if self._ai is None or not settings.llm_enabled:
            return PriceIntakePipeline(self._reader, exports=self._exports)
        client = PlatformModelClient(
            self._ai, self.route, CallLimits(settings.deadline, settings.max_output_tokens)
        )
        return PriceIntakePipeline(
            self._reader,
            LlmSheetMapper(client, self._cache),
            LlmTextExtractor(client, self._cache, settings),
            exports=self._exports,
        )

    async def route(self) -> ModelRoute | None:
        """The `price_import` role's models, else the settings' models, else none."""
        routes = self._ports.all(MODEL_ROUTES) if self._ports is not None else ()
        if routes:
            try:
                return await routes[0].platform_route(ModelRole.PRICE_IMPORT)
            except ModelRoleUnconfiguredError:
                log.warning("У роли импорта прайсов нет модели: беру PRICE_PARSER_MODELS")
        return fallback_route(self._settings.model_list)


def fallback_route(models: Sequence[str]) -> ModelRoute | None:
    """The settings' models as a route on OpenRouter, the first as the primary."""
    refs = [ModelRef(Provider.OPENROUTER, model) for model in models]
    return ModelRoute(refs[0], tuple(refs[1:])) if refs else None
