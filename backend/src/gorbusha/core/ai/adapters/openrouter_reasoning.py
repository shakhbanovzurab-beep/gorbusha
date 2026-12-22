"""Models that refuse a request with their reasoning turned off.

A caller that wants no reasoning (`ReasoningEffort.NONE`) sends `reasoning.enabled: false`.
Some models reject that with 400 "Reasoning is mandatory for this endpoint and cannot be
disabled", and a provider may start to do so at any time: Google's Gemini 3.8 Flash did in
December 2026. `minimal`, the least effort, is accepted by those models and spends almost
no tokens (checked against the live API on 2026-12-22). A process learns such a model from
its first refusal, which costs nothing, and asks it for `minimal` from then on.
"""

from dataclasses import replace

import structlog

from gorbusha.core.ai.calls import ModelRef
from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort

log = structlog.stdlib.get_logger(__name__)


class MandatoryReasoning:
    """The models of this process whose reasoning cannot be turned off."""

    def __init__(self) -> None:
        self._models: set[str] = set()

    def fitted(self, model: ModelRef, request: ChatRequest) -> ChatRequest:
        """The request as the model takes it: the least reasoning where none is refused."""
        if request.reasoning is ReasoningEffort.NONE and model.model in self._models:
            return replace(request, reasoning=ReasoningEffort.MINIMAL)
        return request

    def learn(self, model: ModelRef, sent: ChatRequest) -> bool:
        """Remember a model that refused; whether asking it again would change anything."""
        if sent.reasoning is not ReasoningEffort.NONE:
            return False
        self._models.add(model.model)
        log.info("Модель не отключает рассуждение: прошу минимальное", model=model.model)
        return True
