"""The provider port over the run's slot and the scripted providers, for the AI tests."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

import httpx
import sqlalchemy as sa
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.adapters.gemini_live import GeminiLive
from gorbusha.core.ai.adapters.mistral_ocr import MistralOcr
from gorbusha.core.ai.adapters.openai_realtime import OpenAiRealtime
from gorbusha.core.ai.adapters.openrouter import OpenRouter
from gorbusha.core.ai.admission import Admission, AiClients
from gorbusha.core.ai.calls import (
    CallClass,
    CallContext,
    CallOrigin,
    ModelRef,
    ModelRoute,
    PlatformAccount,
    Provider,
)
from gorbusha.core.ai.costs.billing import BillingMarks
from gorbusha.core.ai.costs.metrics import AiMetrics
from gorbusha.core.ai.costs.settlement import CostSettlements, SettledCost
from gorbusha.core.ai.costs.writer import CostWriter
from gorbusha.core.ai.limits import MEGABYTE, InputCaps
from gorbusha.core.ai.port import AiProviders, UserGuards
from gorbusha.core.ai.pricing.prices import PriceBook
from gorbusha.core.ai.pricing.records import ProviderPrice
from gorbusha.core.ai.recording import CallRecorder
from gorbusha.core.ai.resilience.breakers import Breakers
from gorbusha.core.ai.resilience.metrics import ResilienceMetrics
from gorbusha.core.ai.resilience.operations import Resilience
from gorbusha.core.ai.resilience.retries import RetryBudget
from gorbusha.core.ai.resilience.routing import RouteRunner
from gorbusha.core.ai.resilience.slots import ProviderSlots
from gorbusha.core.ai.resilience.streams import StreamCap
from gorbusha.core.ai.results import Unit
from gorbusha.core.ai.sessions.live import LiveSessions
from gorbusha.core.ai.sessions.minutes import MinuteRows
from gorbusha.core.ai.spend.guard import Ceilings, SpendGuard, SpendMetrics
from gorbusha.core.ai.spend.kill_switch import KillSwitch
from gorbusha.core.ai.telemetry import CallTelemetry
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.exchange_rates.rates import ExchangeRates
from gorbusha.core.exchange_rates.records import ExchangeRate
from gorbusha.core.idempotency.batch import EffectBatch
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.payloads import TaskPayload
from tests.core.kv.outages import closed_port, redis_url
from tests.doubles.business_calendar import MOSCOW
from tests.doubles.openrouter import ScriptedOpenRouter

USER_ID = uuid.UUID("0190f0f0-0000-7000-8000-0000000000a1")
ORG_ID = uuid.UUID("0190f0f0-0000-7000-8000-0000000000b1")
CHAT_MODEL = ModelRef(Provider.OPENROUTER, "probe/chat")
# Тесты счёта потоков ждут Valkey дольше 50 мс: под нагрузкой CI ответ опаздывает, а сбой
# Valkey проигрывают отдельные тесты со своим клиентом.
COUNTING_DEADLINE = 5.0
ROUTE = ModelRoute(CHAT_MODEL)


def context(
    effect_key: str = "probe:1",
    *,
    consent: bool = True,
    deadline: timedelta | None = None,
) -> CallContext:
    """A user's interactive call in a company."""
    return CallContext(
        effect_key=effect_key,
        feature="probe.chat",
        call_class=CallClass.STANDARD,
        origin=CallOrigin.INTERACTIVE,
        scope=TenancyScope(USER_ID, ORG_ID),
        cross_border_consent=consent,
        deadline=deadline,
    )


@dataclass
class RecordingSettlement:
    """A slice's settlement that records each cost it settled, in the row's transaction."""

    name: str = "probe.settlement"
    settled: list[SettledCost] = field(default_factory=list)

    async def settle(self, session: AsyncSession, cost: SettledCost) -> None:
        """Record the cost after touching the session, as a real debit would."""
        await session.execute(sa.text("SELECT 1"))
        self.settled.append(cost)


@dataclass
class RecordingSender:
    """The task sender of the deferred record: records tasks, or fails as planned."""

    failing: bool = False
    sent: list[tuple[str, TaskPayload]] = field(default_factory=list)

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        """Record the task, or fail like an unreachable Valkey."""
        if self.failing:
            raise TaskQueueUnavailableError(task.queue)
        self.sent.append((task.name, payload))
        return uuid.uuid4().hex


@dataclass
class ManualClock:
    """Monotonic time a test moves by hand; its sleep moves it instead of waiting."""

    now: float = 1000.0

    def __call__(self) -> float:
        """The current reading."""
        return self.now

    async def sleep(self, seconds: float) -> None:
        """Pass the time at once."""
        self.now += seconds


@dataclass
class AiBench:
    """The port and what a test inspects around it."""

    providers: AiProviders
    openrouter: ScriptedOpenRouter
    minutes: MinuteRows
    clock: ManualClock
    settlement: RecordingSettlement
    sender: RecordingSender
    writer: CostWriter
    registry: CollectorRegistry
    # Спаны вызовов провайдера: тест проверяет, что в них нет текста.
    spans: InMemorySpanExporter

    def sample(self, name: str, **labels: str) -> float:
        """A metric sample, 0 when never recorded."""
        return self.registry.get_sample_value(name, labels) or 0.0


@dataclass(frozen=True)
class Doubles:
    """Provider clients and Valkey for a bench; an absent provider is disabled.

    `openrouter` replaces the scripted OpenRouter's client, for a provider with other habits.
    Without `valkey` the bench meets a Valkey that refuses every connection: standard calls
    go on unguarded and breakers stay in the process, as during a Valkey outage.
    """

    openrouter: httpx.AsyncClient | None = None
    realtime: OpenAiRealtime | None = None
    gemini: GeminiLive | None = None
    mistral: httpx.AsyncClient | None = None
    valkey: Redis | None = None
    ceilings: Ceilings | None = None
    kill_switch: bool = False


NO_DOUBLES = Doubles()
# Потолки стенда настолько высоки, что не мешают тестам, которые проверяют не деньги.
OPEN_CEILINGS = Ceilings(
    global_hour=10**12, global_day=10**12,
    platform={account.value: (10**12, 10**12) for account in PlatformAccount},
)  # fmt: skip


def unreachable_valkey() -> Redis:
    """A Valkey client whose every connection is refused at once."""
    return Redis.from_url(redis_url(closed_port()).get_secret_value())


def guards(valkey: Redis, registry: CollectorRegistry) -> Resilience:
    """Breakers, slots and the retry budget over the given Valkey; small slot limits."""
    metrics = ResilienceMetrics(registry)
    limits = dict.fromkeys(Provider, 4)
    return Resilience(
        breakers=Breakers(valkey, metrics),
        slots=ProviderSlots(valkey, limits, metrics, call_wait=0.2),
        retries=RetryBudget(metrics),
        metrics=metrics,
    )


def ai_bench(
    transactions: Transactions,
    *,
    enabled: bool = True,
    doubles: Doubles = NO_DOUBLES,
    model_providers: Mapping[str, tuple[str, ...]] | None = None,
) -> AiBench:
    """The port over the given database; without a key when `enabled` is False."""
    registry = CollectorRegistry()
    metrics = AiMetrics(registry)
    settlement = RecordingSettlement()
    settlements = CostSettlements()
    settlements.install([settlement])
    sender = RecordingSender()
    effect_keys = EffectKeyMetrics(registry)
    effects = (EffectLedger(effect_keys), EffectBatch(effect_keys))
    valkey = doubles.valkey or unreachable_valkey()
    marks = BillingMarks(valkey, registry)
    writer = CostWriter(transactions, effects, settlements, sender, (metrics, marks))
    recorder = CallRecorder(writer, ExchangeRates(transactions, registry), metrics, marks)
    clock = ManualClock()
    minutes = MinuteRows(recorder, clock=clock)
    scripted = ScriptedOpenRouter()
    clients = AiClients(
        openrouter=OpenRouter(doubles.openrouter or scripted.client()) if enabled else None,
        openai_realtime=doubles.realtime,
        gemini_live=doubles.gemini,
        mistral=MistralOcr(doubles.mistral) if enabled and doubles.mistral else None,
    )
    spend = SpendGuard(
        valkey, doubles.ceilings or OPEN_CEILINGS,
        KillSwitch(valkey, forced=doubles.kill_switch), SpendMetrics(registry), MOSCOW,
    )  # fmt: skip
    writer.observe(spend.count)
    spans = InMemorySpanExporter()
    tracing = TracerProvider(shutdown_on_exit=False)
    tracing.add_span_processor(SimpleSpanProcessor(spans))
    runner = RouteRunner(
        Admission(PriceBook(transactions), metrics), recorder, guards(valkey, registry), spend,
        CallTelemetry(registry, tracing),
    )  # fmt: skip
    sessions = LiveSessions(minutes, spend, connect_timeout=5.0, renew_every=0.2)
    limits = UserGuards(
        InputCaps(context_tokens=32_000, images=6, image_bytes=8 * MEGABYTE),
        StreamCap(valkey, cap=2, deadline=COUNTING_DEADLINE),
    )
    providers = AiProviders(clients, runner, sessions, limits, model_providers)
    return AiBench(providers, scripted, minutes, clock, settlement, sender, writer, registry, spans)


async def set_prices(transactions: Transactions, model: ModelRef, **prices: str) -> None:
    """Prices in force for a model, by unit value: `input_token="0.000001"`."""
    rows = [
        {"id": uuid.uuid7(), "provider": model.provider.value, "model": model.model,
         "unit": Unit(unit).value, "price_usd": Decimal(price),
         "effective_from": sa.func.now() - timedelta(minutes=1), "source": "operator"}
        for unit, price in prices.items()
    ]  # fmt: skip
    async with transactions.begin(TenancyScope()) as session:
        await session.execute(sa.insert(ProviderPrice).values(rows))


async def set_rate(transactions: Transactions, value: str) -> None:
    """A USD/RUB rate fetched now."""
    async with transactions.begin(TenancyScope()) as session:
        await session.execute(
            sa.insert(ExchangeRate).values(
                id=uuid.uuid7(),
                currency_pair="USD/RUB",
                rate=Decimal(value),
                source="cbr",
                fetched_at=sa.func.now(),
            )
        )
