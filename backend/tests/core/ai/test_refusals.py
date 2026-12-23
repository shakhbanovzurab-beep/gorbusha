"""What a provider's refusal leaves in the log, and a model whose reasoning cannot be off."""

import json
from dataclasses import replace

import httpx
import pytest
from structlog.testing import capture_logs

from gorbusha.core.ai.adapters.openrouter import OpenRouter
from gorbusha.core.ai.calls import ModelRef, Provider
from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.ai.requests import ChatMessage, ChatRequest, ReasoningEffort, Role, TextPart
from gorbusha.core.ai.transport.refusals import refusal_facts
from tests.doubles.openrouter import ScriptedOpenRouter, chat_answer, stream_answer, usage

MODEL = ModelRef(Provider.OPENROUTER, "google/gemini-3.8-flash")
PATH = "chat/completions"
QUESTION = ChatRequest(
    messages=(ChatMessage(Role.USER, (TextPart("Name it."),)),),
    max_output_tokens=64,
    reasoning=ReasoningEffort.NONE,
)
OFF = {"enabled": False}
MINIMAL = {"effort": "minimal"}
MANDATORY = "Reasoning is mandatory for this endpoint and cannot be disabled."


def refused(status: int, message: str, **metadata: object) -> httpx.Response:
    """An error answer in OpenRouter's shape."""
    error = {"message": message, "code": status, "metadata": metadata}
    return httpx.Response(status, json={"error": error})


def asked(openrouter: ScriptedOpenRouter) -> list[object]:
    """The `reasoning` of every request sent, in order."""
    return [body["reasoning"] for body in openrouter.bodies(PATH)]


async def test_a_model_that_must_reason_is_asked_again_once_and_remembered() -> None:
    openrouter = ScriptedOpenRouter()
    openrouter.answer(PATH, refused(400, MANDATORY))
    openrouter.answer(PATH, chat_answer("Vacuum prices", usage(9, 3)))
    openrouter.answer(PATH, chat_answer("Best sellers", usage(9, 3)))
    async with openrouter.client() as client:
        adapter = OpenRouter(client)
        first = await adapter.chat(MODEL, QUESTION)
        second = await adapter.chat(MODEL, QUESTION)

    assert (first.text, second.text) == ("Vacuum prices", "Best sellers")
    assert asked(openrouter) == [OFF, MINIMAL, MINIMAL]


async def test_a_stream_of_a_model_that_must_reason_starts_again() -> None:
    openrouter = ScriptedOpenRouter()
    openrouter.answer(PATH, refused(400, MANDATORY))
    openrouter.answer(PATH, stream_answer(["Hel", "lo"], usage(9, 2)))
    async with openrouter.client() as client:
        deltas = [delta async for delta in OpenRouter(client).stream_chat(MODEL, QUESTION)]

    assert "".join(delta.text for delta in deltas) == "Hello"
    assert asked(openrouter) == [OFF, MINIMAL]


async def test_a_refusal_that_asking_again_cannot_change_is_final() -> None:
    openrouter = ScriptedOpenRouter()
    openrouter.answer(PATH, refused(400, MANDATORY))
    openrouter.answer(PATH, refused(400, MANDATORY))
    low = replace(QUESTION, reasoning=ReasoningEffort.LOW)
    async with openrouter.client() as client:
        adapter = OpenRouter(client)
        with pytest.raises(AiCallError):
            await adapter.chat(MODEL, low)
        with pytest.raises(AiCallError):
            _ = [delta async for delta in adapter.stream_chat(MODEL, low)]

    assert asked(openrouter) == [{"effort": "low"}, {"effort": "low"}]


async def test_the_log_names_the_reason_of_a_refusal() -> None:
    openrouter = ScriptedOpenRouter()
    message = "This request's maximum cost exceeds your available credits. Add credits."
    openrouter.answer(PATH, refused(402, message, reason="weight_exceeds_budget"))
    async with openrouter.client() as client:
        with capture_logs() as logs, pytest.raises(AiCallError):
            await OpenRouter(client).chat(MODEL, QUESTION)

    [entry] = logs
    assert (entry["status"], entry["reason"], entry["detail"]) == (
        402, "weight_exceeds_budget", message,
    )  # fmt: skip


async def test_an_error_inside_a_successful_answer_or_stream_is_logged_too() -> None:
    openrouter = ScriptedOpenRouter()
    error = {"error": {"message": "Provider overloaded", "code": 502}}
    openrouter.answer(PATH, httpx.Response(200, json=error))
    openrouter.answer(PATH, httpx.Response(200, text=f"data: {json.dumps(error)}\n\n"))
    async with openrouter.client() as client:
        adapter = OpenRouter(client)
        with capture_logs() as logs:
            with pytest.raises(AiCallError):
                await adapter.chat(MODEL, QUESTION)
            with pytest.raises(AiCallError):
                _ = [delta async for delta in adapter.stream_chat(MODEL, QUESTION)]

    assert [entry["detail"] for entry in logs] == ["Provider overloaded"] * 2


@pytest.mark.parametrize(
    ("status", "error", "facts"),
    [
        (400, {"message": "Invalid value: 'my secret plan'", "code": 400},
         {"detail": "Invalid value: …"}),
        (401, {"message": "Incorrect API key provided: sk-abcd1234efgh", "code": "invalid_api_key"},
         {"reason": "invalid_api_key", "detail": "Incorrect API key provided: …"}),
        (403, {"message": "Flagged: my secret plan", "metadata": {"reason": "moderation"}},
         {"reason": "moderation"}),
        (200, {"message": "Flagged: my secret plan", "code": 403}, {}),
        (400, {"message": "my secret plan", "metadata": {"raw": "my secret plan"}}, {}),
        (400, {"message": "x" * 500}, {"detail": "x" * 200}),
        (400, {"message": 7, "code": "two words", "metadata": "none"}, {}),
    ],
)  # fmt: skip
def test_the_reason_never_carries_a_piece_of_the_request(
    status: int, error: dict[str, object], facts: dict[str, str]
) -> None:
    assert refusal_facts(status, json.dumps({"error": error})) == facts
    assert refusal_facts(status, json.dumps(error)) == facts


@pytest.mark.parametrize("text", ["", "<html>Bad gateway</html>", "[]", "null"])
def test_an_answer_without_an_error_object_gives_no_reason(text: str) -> None:
    assert refusal_facts(502, text) == {}
