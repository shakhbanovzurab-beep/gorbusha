"""A provider pin belongs to one model and is cleared when another model is called."""

from redis.asyncio import Redis

from gorbusha.core.ai.calls import ModelRoute
from gorbusha.core.ai.requests import ChatRequest
from tests.core.ai.bench import Doubles, ai_bench, context, set_prices
from tests.core.ai.test_routes import FALLBACK, PRIMARY, QUESTION
from tests.doubles.openrouter import chat_answer, usage
from tests.harness.database_access import DatabaseAccess


async def test_a_stale_pin_is_cleared_for_an_unpinned_standard_model(
    db: DatabaseAccess, valkey: Redis
) -> None:
    await set_prices(db.transactions, PRIMARY, input_token="0.000001", output_token="0.000002")
    await set_prices(db.transactions, FALLBACK, input_token="0.000001", output_token="0.000002")
    bench = ai_bench(
        db.transactions, doubles=Doubles(valkey=valkey),
        model_providers={PRIMARY.model: ("deepseek",)},
    )  # fmt: skip
    bench.openrouter.answer("chat/completions", chat_answer("Standard.", usage(10, 2, cost=0.0001)))
    request = ChatRequest(
        messages=QUESTION.messages, max_output_tokens=20, provider_order=("deepseek",)
    )

    result = await bench.providers.chat(context("turn:standard"), ModelRoute(FALLBACK), request)

    assert result.text == "Standard."
    assert bench.openrouter.bodies("chat/completions")[-1].get("provider") is None
