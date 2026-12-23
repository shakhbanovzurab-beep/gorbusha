"""Leo's turns in numbers (agent plan §3.6, Leo §16): closed label sets, no ids, no text.

`gorbusha_agent_turns_total{channel, outcome}` counts runs by how they ended — the objective's
platform failures are `failed`, `process_lost` and `turn_deadline`. The platform's own time on
a turn — its wall time less the model's calls and the tools' time in their slices — is
`gorbusha_agent_platform_overhead_seconds`, whose objective is 500 ms for 95 % of EU turns.
The person's wait for the first word is `gorbusha_agent_ttft_seconds{tier}`, the worker's
pickup of a sent turn `gorbusha_agent_queue_pickup_seconds`, the context's size by segment
`gorbusha_agent_context_tokens{segment}`, how many times a turn asked the model
`gorbusha_agent_turn_rounds`, the turns that had to load a toolset first
`gorbusha_agent_toolset_loads_total{toolset}`, the answers mended before the person had to ask
again `gorbusha_agent_mended_answers_total{reason}` (`empty`: no words to read, asked again;
`length`: cut by the token limit, carried on), a turn's cost
`gorbusha_agent_turn_cost_usd{tier}`. An agent worker holds `gorbusha_agent_active_runs`; the
API counts a stream's resumes by their outcome, and an agent worker
`gorbusha_agent_run_resumes_total{outcome}` — a paused run taken back for its epilogue after its
card, or found without its frame, or already closed.
"""

from collections.abc import Sequence
from typing import Final, Literal

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

from gorbusha.features.agent.domain.budgets import Segment
from gorbusha.features.agent.domain.runs import Channel

TURNS: Final = "gorbusha_agent_turns_total"
OVERHEAD: Final = "gorbusha_agent_platform_overhead_seconds"
PICKUP: Final = "gorbusha_agent_queue_pickup_seconds"
# Границы корзин: 0.5 — цель накладных расходов платформы (§16.3), остальные — для панели.
# Хвосты продлены: p95 хода с многими раундами упирался в последнюю корзину и не читался.
OVERHEAD_BUCKETS: Final = (0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 1.5, 2, 3, 5, 10, 30)
FIRST_WORD_BUCKETS: Final = (0.25, 0.5, 1, 1.5, 2, 3, 3.5, 5, 6, 8, 15, 30, 60, 120)
PICKUP_BUCKETS: Final = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 15)
ROUND_BUCKETS: Final = (1, 2, 3, 4, 6, 8, 12, 20, 40, 100)
TOKEN_BUCKETS: Final = (100, 250, 500, 1_000, 2_000, 4_000, 8_000, 12_000, 16_000)
COST_BUCKETS: Final = (0.0001, 0.0005, 0.001, 0.005, 0.01, 0.05, 0.1, 0.5)
PLATFORM_FAILURES: Final = ("failed", "process_lost", "turn_deadline")


class WorkMetrics:
    """What a turn took: its rounds, the toolsets it lacked, the answers it had to mend."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._rounds = Histogram(
            "gorbusha_agent_turn_rounds",
            "Сколько раз ход Leo спросил модель: каждый раунд — ожидание человека",
            buckets=ROUND_BUCKETS,
            registry=registry,
        )
        self._loads = Counter(
            "gorbusha_agent_toolset_loads",
            "Наборы инструментов, которых ходу не хватило сразу: каждая догрузка — лишний раунд",
            ("toolset",),
            registry=registry,
        )
        self._mended = Counter(
            "gorbusha_agent_mended_answers",
            "Ответы модели, которые ход исправил сам: пустой спрошен заново, обрезанный дописан",
            ("reason",),
            registry=registry,
        )

    def mended(self, reason: Literal["empty", "length"]) -> None:
        """The model was asked once more for an answer the person could not have used."""
        self._mended.labels(reason=reason).inc()

    def worked(self, rounds: int, loaded: Sequence[str]) -> None:
        """How many rounds a finished turn took and the toolsets it had to load."""
        self._rounds.observe(rounds)
        for toolset in loaded:
            self._loads.labels(toolset=toolset).inc()


class RunMetrics:
    """The turns' counters and histograms, in the process's registry."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self.work = WorkMetrics(registry)
        self._turns = Counter(
            TURNS.removesuffix("_total"),
            "Ходы Leo по каналу и тому, как они закончились",
            ("channel", "outcome"),
            registry=registry,
        )
        self._overhead = Histogram(
            OVERHEAD,
            "Время платформы на ходе Leo без модели и инструментов: допуск, контекст, запись конца",
            (),
            buckets=OVERHEAD_BUCKETS,
            registry=registry,
        )
        self._first_word = Histogram(
            "gorbusha_agent_ttft_seconds",
            "Время от вопроса до первого слова ответа Leo по уровню модели",
            ("tier",),
            buckets=FIRST_WORD_BUCKETS,
            registry=registry,
        )
        self._pickup = Histogram(
            PICKUP,
            "Время от допуска хода до того, как его взял воркер ходов",
            buckets=PICKUP_BUCKETS,
            registry=registry,
        )
        self._tokens = Histogram(
            "gorbusha_agent_context_tokens",
            "Размер сегмента контекста хода Leo в оценочных токенах",
            ("segment",),
            buckets=TOKEN_BUCKETS,
            registry=registry,
        )
        self._cost = Histogram(
            "gorbusha_agent_turn_cost_usd",
            "Стоимость хода Leo в долларах по уровню модели",
            ("tier",),
            buckets=COST_BUCKETS,
            registry=registry,
        )
        self._active = Gauge(
            "gorbusha_agent_active_runs", "Ходы, которые ведёт этот воркер ходов", registry=registry
        )
        self._resumes = Counter(
            "gorbusha_agent_resumes",
            "Возобновления потока хода по исходу: отдан или журнал уже истёк",
            ("outcome",),
            registry=registry,
        )
        self._run_resumes = Counter(
            "gorbusha_agent_run_resumes",
            "Прогоны после решения по карточке: эпилог начат, кадр потерян или прогон уже закрыт",
            ("outcome",),
            registry=registry,
        )
        self._handoffs = Counter(
            "gorbusha_agent_segment_handoffs",
            "Передачи хода Leo следующему сегменту по причине",
            ("reason",),
            registry=registry,
        )
        self._continuations = Counter(
            "gorbusha_agent_segment_continuations",
            "Сегменты продолжения хода Leo по исходу",
            ("outcome",),
            registry=registry,
        )

    def ended(self, channel: Channel, outcome: str) -> None:
        """A turn ended with its code."""
        self._turns.labels(channel=channel.value, outcome=outcome).inc()

    def timed(self, overhead: float, first_word: float | None, tier: str) -> None:
        """A turn's platform time and, when it had one, the wait for its first word."""
        self._overhead.observe(overhead)
        if first_word is not None:
            self._first_word.labels(tier=tier).observe(first_word)

    def picked_up(self, seconds: float) -> None:
        """A worker took a sent turn after `seconds`."""
        self._pickup.observe(seconds)

    def context(self, sizes: dict[Segment, int]) -> None:
        """The context's segments of a turn, in estimated tokens."""
        for segment, tokens in sizes.items():
            self._tokens.labels(segment=segment.value).observe(tokens)

    def cost(self, tier: str, usd: float) -> None:
        """What a turn cost."""
        self._cost.labels(tier=tier).observe(usd)

    def active(self, runs: int) -> None:
        """How many runs this worker drives now."""
        self._active.set(runs)

    def resumed(self, outcome: str) -> None:
        """A stream was resumed (`served`) or its log was gone (`gone`)."""
        self._resumes.labels(outcome=outcome).inc()

    def resumed_run(self, outcome: str) -> None:
        """A paused run handed over after its card: resumed, its frame lost, or closed."""
        self._run_resumes.labels(outcome=outcome).inc()

    def segment_handoff(self, reason: str) -> None:
        """A segment ended without ending its run; `reason` is the budget or the hard limit."""
        self._handoffs.labels(reason=reason).inc()

    def segment_continued(self, outcome: str) -> None:
        """A continuation task claimed its segment (`claimed`), or found it gone (`closed`)."""
        self._continuations.labels(outcome=outcome).inc()
