"""The answer's room and "Think longer" (owner's request 2026-12-15).

Every answer gets twice the configured limit and a turn asked to think longer four times,
never over the model's own output limit. Thinking longer also asks for the highest effort,
adds the note that asks for a planned and checked answer, and doubles the rounds before Leo is
asked to conclude and before the round without tools; an ordinary turn keeps its request.
"""

from hypothesis import given
from hypothesis import strategies as st

from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort, Role
from gorbusha.features.agent.application.run_context import text_message
from gorbusha.features.agent.application.thinking import (
    THINK_LONGER_NOTE,
    answer_tokens,
    shaped,
)
from gorbusha.features.agent.domain.budgets import (
    DEEP_HARD_ROUNDS,
    DEEP_SOFT_ROUNDS,
    HARD_ROUNDS,
    SOFT_ROUNDS,
    round_policy,
)

REQUEST = ChatRequest(
    messages=(text_message(Role.USER, "Plan my purchase"),), max_output_tokens=4_096
)


def test_the_room_is_twice_the_limit_and_four_times_to_think_longer() -> None:
    assert answer_tokens(4_096, None, think_longer=False) == 8_192
    assert answer_tokens(4_096, None, think_longer=True) == 16_384
    assert answer_tokens(4_096, 10_000, think_longer=True) == 10_000


@given(
    base=st.integers(min_value=1, max_value=200_000),
    limit=st.none() | st.integers(min_value=1, max_value=200_000),
    deep=st.booleans(),
)
def test_the_room_never_passes_the_model_s_limit(
    base: int, limit: int | None, *, deep: bool
) -> None:
    room = answer_tokens(base, limit, think_longer=deep)

    assert room >= 1
    assert room <= (limit if limit is not None else room)
    assert room == min(base * (4 if deep else 2), limit or base * 4)


def test_thinking_longer_asks_for_the_highest_effort_and_a_checked_answer() -> None:
    ordinary = shaped(REQUEST, 100_000, think_longer=False)
    deep = shaped(REQUEST, 100_000, think_longer=True)

    assert (ordinary.max_output_tokens, ordinary.reasoning, ordinary.messages) == (
        8_192, None, REQUEST.messages,
    )  # fmt: skip
    assert (deep.max_output_tokens, deep.reasoning) == (16_384, ReasoningEffort.HIGH)
    assert deep.messages == (*REQUEST.messages, text_message(Role.USER, THINK_LONGER_NOTE))


def test_thinking_longer_doubles_the_rounds() -> None:
    assert round_policy(SOFT_ROUNDS + 1).conclude
    assert not round_policy(SOFT_ROUNDS + 1, think_longer=True).conclude
    assert round_policy(DEEP_SOFT_ROUNDS + 1, think_longer=True).conclude
    assert not round_policy(HARD_ROUNDS).tools
    assert round_policy(HARD_ROUNDS, think_longer=True).tools
    assert not round_policy(DEEP_HARD_ROUNDS, think_longer=True).tools
