"""The agent slice's settings (`AGENT_*`) and their production check (ADR 0068 AG-D4).

Until studio binds its model routes (agent plan step 18), Leo answers on the standard tier
with the model `AGENT_STANDARD_MODEL` names, through OpenRouter, and hands a call to
`AGENT_STANDARD_FALLBACK_MODEL` when the first is unavailable. `AGENT_UTILITY_MODEL`, with
its own optional fallback, writes the threads' summaries, and a title when Leo's own model gives
none (`application/title_models.py`). Outside development both are required: without the first
Leo cannot answer, without the second the oldest turns drop out of the context instead of
folding.

LangGraph frames a turn (AG-D14) and brings LangChain's tracer, which would send a turn's
messages to LangSmith when `LANGSMITH_TRACING` or `LANGCHAIN_TRACING_V2` is on. A person's
conversation never leaves the platform that way, so a process with either on does not start,
in any environment.
"""

from collections.abc import Iterator
from typing import Self

from pydantic import SecretStr, model_validator

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.config.gate import GateViolation
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.sections import SettingsSection


class AgentSettings(SettingsSection):
    """Which models Leo answers with, and how the skills store reads GitHub."""

    # Модель OpenRouter стандартного уровня, например google/gemini-3.8-flash.
    agent_standard_model: str | None = None
    # Запасная модель того же уровня: ей переходит вызов, когда основная недоступна.
    agent_standard_fallback_model: str | None = None
    # Служебная модель: сжатие старых ходов в сводку вне пути ответа и запас для названий
    # тредов — сами названия даёт модель Leo.
    agent_utility_model: str | None = None
    agent_utility_fallback_model: str | None = None
    # Модель OpenRouter, что рисует картинки Leo администратора (`images.draw`); без неё
    # инструмент отвечает `unavailable`. Цена — за токены картинки, из ежедневной синхронизации.
    agent_image_model: str | None = None
    # Controlled Determinism: temperature 0, fixed routing order, the run's versions and
    # fingerprints recorded. Turn it off to restore studio's temperature and the bound
    # routing/effort judges.
    agent_controlled_determinism: bool = True
    # Токен GitHub хранилища навыков: 5 000 запросов в час вместо 60; без него — анонимно.
    agent_github_token: SecretStr | None = None
    # Трассировка LangChain в LangSmith: разговоры не уходят с платформы, поэтому всегда выключена.
    langsmith_tracing: bool = False
    langchain_tracing_v2: bool = False

    @model_validator(mode="after")
    def no_tracing_outside(self) -> Self:
        """Refuse LangSmith tracing: it would send a person's conversation off the platform."""
        if self.langsmith_tracing or self.langchain_tracing_v2:
            message = "трассировка LangSmith выключена всегда: разговоры не покидают платформу"
            raise ValueError(message)
        return self

    def standard_route(self) -> ModelRoute | None:
        """The standard tier's route, or None while no model is set."""
        return route_of(self.agent_standard_model, self.agent_standard_fallback_model)

    def github_token(self) -> str | None:
        """The skills store's GitHub token; None, or empty, reads anonymously."""
        token = self.agent_github_token.get_secret_value() if self.agent_github_token else ""
        return token or None

    def image_route(self) -> ModelRoute | None:
        """The route of the operator's pictures, or None while no model is set."""
        return route_of(self.agent_image_model, None)

    def utility_route(self) -> ModelRoute | None:
        """The utility model's route: summaries and the titles' reserve; None while unset."""
        return route_of(self.agent_utility_model, self.agent_utility_fallback_model)


def route_of(model: str | None, fallback: str | None) -> ModelRoute | None:
    """A route through OpenRouter: the model, then its fallback when one is set."""
    if not model:
        return None
    fallbacks = (ModelRef(Provider.OPENROUTER, fallback),) if fallback else ()
    return ModelRoute(ModelRef(Provider.OPENROUTER, model), fallbacks)


def agent_model_set(settings: Settings) -> Iterator[GateViolation]:
    """Outside development Leo has its standard and its utility model."""
    agent = settings.features.get(AgentSettings)
    if not agent.agent_standard_model:
        yield GateViolation(
            "AGENT_STANDARD_MODEL", "без модели стандартного уровня Leo не отвечает"
        )
    if not agent.agent_utility_model:
        yield GateViolation(
            "AGENT_UTILITY_MODEL", "без служебной модели треды Leo не получают сводок"
        )
