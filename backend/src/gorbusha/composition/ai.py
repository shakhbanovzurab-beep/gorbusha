"""The AI provider port and the exchange rates of a process, built once and closed at stop.

A provider's client exists only with its key: without it the provider is disabled, its
calls are refused (`model_unavailable`) and the start says so in the log; the gate requires
the keys outside development. A separate HTTP client serves core's own outbound calls, such
as the Central Bank's rates. The minute rows of live sessions are flushed while the process
runs and once more at stop, before the databases close.
"""

from collections.abc import Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any, Final

import httpx
import structlog
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import CollectorRegistry
from pydantic import HttpUrl, SecretStr
from redis.asyncio import Redis

from gorbusha.composition.ai_spend import spend_control, user_guards
from gorbusha.core.ai.adapters.gemini_live import GEMINI_API, GeminiLive, gemini_client
from gorbusha.core.ai.adapters.mistral_ocr import MISTRAL_API, MistralOcr, mistral_client
from gorbusha.core.ai.adapters.openai_realtime import OPENAI_REALTIME, OpenAiRealtime
from gorbusha.core.ai.adapters.openrouter import (
    OPENROUTER_API,
    KeyProvider,
    OpenRouter,
    openrouter_client,
)
from gorbusha.core.ai.admission import Admission, AiClients
from gorbusha.core.ai.calls import Provider
from gorbusha.core.ai.costs.billing import BillingMarks
from gorbusha.core.ai.costs.reconciliation import CostReconciliation, reconcile_costs_handler
from gorbusha.core.ai.costs.settlement import CostSettlements
from gorbusha.core.ai.costs.writer import CostWriter, WorkSender, record_cost_handler
from gorbusha.core.ai.keys import ProviderKeyStore
from gorbusha.core.ai.listing import ModelListing, OpenRouterModels
from gorbusha.core.ai.metrics import AiMetrics
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.pricing.prices import PriceBook
from gorbusha.core.ai.pricing.sync import price_sync_handler
from gorbusha.core.ai.recording import CallRecorder
from gorbusha.core.ai.resilience.breakers import Breakers
from gorbusha.core.ai.resilience.metrics import ResilienceMetrics
from gorbusha.core.ai.resilience.operations import Resilience
from gorbusha.core.ai.resilience.retries import RetryBudget
from gorbusha.core.ai.resilience.routing import RouteRunner
from gorbusha.core.ai.resilience.slots import ProviderSlots
from gorbusha.core.ai.sessions.live import LiveSessions
from gorbusha.core.ai.sessions.minutes import MinuteRows
from gorbusha.core.ai.spend.alert import SpendAlert
from gorbusha.core.ai.spend.counters import micro_usd
from gorbusha.core.ai.spend.operator import SpendOperator
from gorbusha.core.ai.telemetry import CallTelemetry
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.sections import AiSettings
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.exchange_rates.fetch import rate_fetch_handler
from gorbusha.core.exchange_rates.rates import ExchangeRates
from gorbusha.core.idempotency.batch import EffectBatch
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.tasks.declaration import TaskHandler

OUTBOUND_TIMEOUT: Final = httpx.Timeout(10.0)
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PlatformAi:
    """The port, the rates, the settlement hook and what core's AI tasks need."""

    providers: AiProviders
    operator: SpendOperator
    rates: ExchangeRates
    settlements: CostSettlements
    writer: CostWriter
    transactions: Transactions
    outbound: httpx.AsyncClient
    cbr_url: str
    openrouter_url: str
    reconciliation: CostReconciliation
    listing: ModelListing

    def task_handlers(self) -> list[TaskHandler[Any]]:
        """The deferred cost record, the reconciliation, the rate fetch and the price sync."""
        return [
            record_cost_handler(self.writer),
            reconcile_costs_handler(self.reconciliation),
            rate_fetch_handler(self.transactions, self.outbound, self.cbr_url),
            price_sync_handler(self.transactions, self.outbound, self.openrouter_url),
        ]


@dataclass(frozen=True, slots=True)
class AiDependencies:
    """What the port is built on: the database, the task sender, the ledger, the registry."""

    transactions: Transactions
    sender: WorkSender
    effects: EffectLedger
    batch: EffectBatch
    valkey: Redis
    outbox: EventOutbox
    registry: CollectorRegistry
    tracer_provider: TracerProvider


def resilience(ai: AiSettings, dependencies: AiDependencies) -> Resilience:
    """Breakers and slots in Valkey, the retry budget of the process."""
    metrics = ResilienceMetrics(dependencies.registry)
    limits = {
        Provider.OPENROUTER: ai.openrouter_slots,
        Provider.MISTRAL: ai.mistral_slots,
        Provider.OPENAI: ai.openai_realtime_slots,
        Provider.GOOGLE: ai.google_live_slots,
    }
    return Resilience(
        breakers=Breakers(dependencies.valkey, metrics),
        slots=ProviderSlots(dependencies.valkey, limits, metrics),
        retries=RetryBudget(metrics),
        metrics=metrics,
    )


def provider_client(
    name: str,
    key: SecretStr | None,
    base_url: HttpUrl | None,
    build: tuple[str, Callable[[str, str], httpx.AsyncClient]],
    stack: AsyncExitStack,
) -> httpx.AsyncClient | None:
    """The client of a provider with a key, closed with the stack; None and a log line without."""
    if key is None:
        log.warning("Провайдер ИИ выключен: нет ключа", provider=name)
        return None
    default_url, factory = build
    client = factory(key.get_secret_value(), default_url if base_url is None else str(base_url))
    stack.push_async_callback(client.aclose)
    return client


def spend_alert(
    settings: Settings, dependencies: AiDependencies, transactions: Transactions
) -> SpendAlert:
    """The operator's alert on a user's spend in the business day."""
    return SpendAlert(
        dependencies.valkey, transactions, dependencies.outbox,
        micro_usd(settings.spend.ai_user_daily_alert_usd), settings.calendar.business,
    )  # fmt: skip


def open_clients(
    settings: Settings, stack: AsyncExitStack, openrouter_key: KeyProvider | None = None
) -> AiClients:
    """The provider adapters of the process; OpenRouter's key may change without a restart."""
    ai = settings.ai
    openrouter = provider_client(
        "openrouter",
        ai.openrouter_api_key,
        ai.openrouter_base_url,
        (OPENROUTER_API, openrouter_client),
        stack,
    )
    mistral = provider_client(
        "mistral", ai.mistral_api_key, ai.mistral_base_url, (MISTRAL_API, mistral_client), stack
    )
    return AiClients(
        openrouter=OpenRouter(openrouter, openrouter_key) if openrouter is not None else None,
        openai_realtime=realtime_client(ai),
        gemini_live=gemini_live(ai, stack),
        mistral=MistralOcr(mistral) if mistral is not None else None,
    )


def realtime_client(ai: AiSettings) -> OpenAiRealtime | None:
    """OpenAI Realtime with its key; a socket per session, nothing to close at stop."""
    if ai.openai_api_key is None:
        log.warning("Провайдер ИИ выключен: нет ключа", provider="openai")
        return None
    url = OPENAI_REALTIME if ai.openai_realtime_url is None else str(ai.openai_realtime_url)
    return OpenAiRealtime(ai.openai_api_key.get_secret_value(), url)


def gemini_live(ai: AiSettings, stack: AsyncExitStack) -> GeminiLive | None:
    """Gemini Live with its key; its client closes with the stack."""
    if ai.google_live_api_key is None:
        log.warning("Провайдер ИИ выключен: нет ключа", provider="google")
        return None
    base_url = GEMINI_API if ai.google_live_base_url is None else str(ai.google_live_base_url)
    client = gemini_client(ai.google_live_api_key.get_secret_value(), base_url)
    stack.callback(client.close)
    stack.push_async_callback(client.aio.aclose)
    return GeminiLive(client)


async def open_ai(
    settings: Settings, dependencies: AiDependencies, stack: AsyncExitStack
) -> PlatformAi:
    """Build the port over the process's clients; the clients close with the stack."""
    transactions, registry = dependencies.transactions, dependencies.registry
    outbound = httpx.AsyncClient(timeout=OUTBOUND_TIMEOUT)
    stack.push_async_callback(outbound.aclose)
    crypto = settings.crypto
    ring = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    keys = ProviderKeyStore(transactions, ring, settings.ai.openrouter_api_key)

    async def openrouter_key() -> str | None:
        key = await keys.openrouter()
        return None if key is None else key.get_secret_value()

    clients = open_clients(settings, stack, openrouter_key)
    metrics = AiMetrics(registry)
    marks = BillingMarks(dependencies.valkey, registry)
    rates = ExchangeRates(transactions, registry)
    settlements = CostSettlements()
    writer = CostWriter(
        transactions,
        (dependencies.effects, dependencies.batch),
        settlements,
        dependencies.sender,
        (metrics, marks),
    )
    recorder = CallRecorder(writer, rates, metrics, marks)
    minutes = MinuteRows(recorder)
    await stack.enter_async_context(minutes.running())
    spend, operator = spend_control(
        settings, dependencies.valkey, dependencies.registry, transactions, stack
    )
    writer.observe(spend.count)
    writer.observe(spend_alert(settings, dependencies, transactions).observe)
    prices = PriceBook(transactions)
    admission = Admission(prices, metrics)
    telemetry = CallTelemetry(registry, dependencies.tracer_provider)
    runner = RouteRunner(
        admission, recorder, resilience(settings.ai, dependencies), spend, telemetry
    )
    guards = user_guards(settings.ai_guards, dependencies.valkey)
    providers = AiProviders(
        clients, runner, LiveSessions(minutes, spend), guards, settings.ai.ai_model_providers
    )
    base = settings.ai.openrouter_base_url
    openrouter_url = OPENROUTER_API if base is None else str(base)
    return PlatformAi(
        providers=providers,
        operator=operator,
        rates=rates,
        settlements=settlements,
        writer=writer,
        transactions=transactions,
        outbound=outbound,
        cbr_url=str(settings.exchange_rates.cbr_daily_url),
        openrouter_url=openrouter_url,
        reconciliation=CostReconciliation(transactions, marks, registry),
        listing=ModelListing(OpenRouterModels(outbound, openrouter_url), prices),
    )
