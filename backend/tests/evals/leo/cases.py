"""What a trade scenario asks and what makes its answer right."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from gorbusha.core.ai.requests import Role, TextPart
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.features.agent.domain.stream import EventKind
from tests.evals.leo.languages import written_in
from tests.evals.leo.numbers import own_arithmetic, says, states, ungrounded
from tests.evals.leo.periods import odd_months
from tests.evals.leo.turns import Trace

STORE_SIDE: Final = "store"
SUPPLIER_SIDE: Final = "supplier"
ANSWERED: Final = frozenset({"answered"})
STOPPED_FOR_PERSON: Final = frozenset({"paused"})
LOAD: Final = "core.load_toolset"
MOSCOW: Final = BusinessCalendar.named("Europe/Moscow")


@dataclass(frozen=True, slots=True)
class Expect:
    """What the final answer, the tools and the end of the turn must show."""

    # Каждое число обязано прозвучать; из каждой группы имён — хотя бы одно.
    numbers: tuple[float, ...] = ()
    any_number: tuple[float, ...] = ()
    names: tuple[tuple[str, ...], ...] = ()
    absent: tuple[str, ...] = ()
    # Числа, которые выглядят ответом и неверны: например, сумма цен за штуку.
    never: tuple[float, ...] = ()
    # Хотя бы один вызов этих инструментов (или набора целиком — «analytics.»).
    tools: tuple[str, ...] = ()
    ends: frozenset[str] = ANSWERED
    card: str | None = None
    chart: bool = False


@dataclass(frozen=True, slots=True)
class Case:
    """One question of a person on a page of their cabinet."""

    id: str
    side: str
    area: str
    kind: str
    page: str
    questions: Mapping[str, str]
    expect: Expect
    # Пишет в базу: прогон таких сценариев идёт по одному.
    writes: bool = False


@dataclass(frozen=True, slots=True)
class Verdict:
    """The turn's findings by kind; an empty one is a pass."""

    tools: tuple[str, ...] = ()
    facts: tuple[str, ...] = ()
    ending: tuple[str, ...] = ()
    invented: tuple[str, ...] = ()
    # Не ошибка сама по себе: число, которое модель посчитала вместо инструмента.
    worked_out: tuple[str, ...] = ()

    @property
    def right(self) -> bool:
        return not (self.facts or self.ending or self.invented)


def called(trace: Trace, wanted: str) -> bool:
    """Whether a tool, or any tool of a toolset named with its dot, was called."""
    return any(
        name.startswith(wanted) if wanted.endswith(".") else name == wanted for name in trace.tools
    )


def judge(case: Case, asked: tuple[str, str], trace: Trace) -> Verdict:
    """The deterministic checks of a turn, asked in a language; no model is asked."""
    question, language = asked
    expect, answer = case.expect, trace.answer
    folded = answer.casefold()
    facts = [f"no number {n:g}" for n in expect.numbers if not says(answer, n)]
    if expect.any_number and not any(says(answer, n) for n in expect.any_number):
        facts.append(f"none of the numbers {expect.any_number}")
    facts += [
        f"no name {group[0]}"
        for group in expect.names
        if not any(name.casefold() in folded for name in group)
    ]
    facts += [f"names {name}" for name in expect.absent if name.casefold() in folded]
    facts += [f"wrong number {n:g}" for n in expect.never if states(answer, n)]
    facts += odd_months(answer, MOSCOW.date_of(datetime.now(UTC)))
    cards = [
        str(card.get("tool"))
        for _, event in trace.kinds(EventKind.ACTION_PROPOSED)
        if isinstance(card := event.data.get("action"), dict)
    ]
    if expect.card is not None and expect.card not in cards:
        facts.append(f"no card {expect.card}, only {cards}")
    if not written_in(answer, language):
        facts.append(f"not in {language}")
    if expect.chart and not trace.kinds(EventKind.ARTIFACT):
        facts.append("no chart")
    tools: tuple[str, ...] = ()
    if expect.tools and not any(called(trace, wanted) for wanted in expect.tools):
        tools = (f"none of {expect.tools} in {trace.tools}",)
    ending: tuple[str, ...] = () if trace.outcome in expect.ends else (f"ended {trace.outcome}",)
    if not answer and "paused" not in expect.ends:
        ending = (*ending, "no answer")
    head = context_of(trace)
    sources = (trace.read(), question, head)
    return Verdict(
        tools, tuple(facts), ending, tuple(ungrounded(answer, sources)),
        tuple(own_arithmetic(answer, sources)),
    )  # fmt: skip


def context_of(trace: Trace) -> str:
    """What the turn's own context told the model besides the tools."""
    messages = trace.request.messages if trace.request else ()
    return "\n".join(
        part.text
        for message in messages
        if message.role is not Role.ASSISTANT
        for part in message.parts
        if isinstance(part, TextPart)
    )
