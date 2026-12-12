"""Admin > AI models on the API: the cabinet's contract over the catalogue, F6's reports and
OpenRouter's balance (studio plan §3.5, step 4)."""

from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal

import httpx
import pytest_asyncio
from sqlalchemy.dialects.postgresql import insert

from gorbusha.core.ai.costs.entries import CostEntry
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.studio.infrastructure.platform_records import CatalogueRecord
from tests.core.ai.bench import USER_ID, ai_bench
from tests.features.studio.ai_models_bench import FLASH, NOW, SCRIBE, ScreenBench, screen_bench
from tests.features.studio.catalogue_bench import entry, openrouter_list, price
from tests.harness.database_access import DatabaseAccess


@pytest_asyncio.fixture
async def screen(db: DatabaseAccess) -> AsyncIterator[ScreenBench]:
    """The screen's routes over the slot."""
    async with screen_bench(db) as bench:
        yield bench


def balance(total: float, used: float) -> httpx.Response:
    """OpenRouter's answer to the credits endpoint."""
    return httpx.Response(200, json={"data": {"total_credits": total, "total_usage": used}})


async def spent(
    db: DatabaseAccess,
    model: str,
    cost: str,
    *,
    when: datetime = NOW,
    use: tuple[str, str] = ("openrouter", "leo.turn"),
) -> None:
    """A recorded call of a person on a model: its provider and feature."""
    entry = CostEntry.model_validate(
        {
            "user_id": USER_ID,
            "cost_id": new_id(),
            "created_at": when,
            "effect_key": f"screen:{new_id().hex}",
            "provider": use[0],
            "model": model,
            "kind": "chat",
            "feature": use[1],
            "call_class": "standard",
            "origin": "interactive",
            "outcome": "ok",
            "input_tokens": 1000,
            "output_tokens": 200,
            "cost_usd": Decimal(cost),
            "cost_source": "reported",
            "exchange_rate_used": Decimal("90.0000"),
            "cost_rub": Decimal(cost) * 90,
        }
    )
    await ai_bench(db.transactions).writer.write(entry)


async def scribe_in_catalogue(db: DatabaseAccess) -> None:
    """The transcription model the migration seeds; the harness clears the catalogue between
    tests, so the test puts the row back itself instead of depending on running first."""
    async with db.transactions.begin(TenancyScope()) as session:
        await session.execute(
            insert(CatalogueRecord)
            .values(
                id="elevenlabs-scribe-v2", openrouter_id=SCRIBE, name="ElevenLabs Scribe v2",
                maker="ElevenLabs", context_length=0, max_output_tokens=0,
                capabilities=["text"], supports_temperature=False, supports_reasoning=False,
                tier="standard", enabled=True,
            )
            .on_conflict_do_nothing(index_elements=["openrouter_id"])
        )  # fmt: skip


async def test_the_screen_shows_the_catalogue_its_prices_spend_and_the_balance(
    screen: ScreenBench, db: DatabaseAccess
) -> None:
    await price(db, FLASH, "0.000004125")
    screen.openrouter.answer("models", openrouter_list(entry(FLASH, image=True)))
    added = await screen.admin.post("/v1/admin/ai-models", json={"openrouter_id": FLASH})
    model_id = added.json()["id"]
    await screen.admin.patch(f"/v1/admin/ai-models/{model_id}", json={"enabled": True})
    await screen.admin.put("/v1/admin/ai-models/defaults/leo", json={"model_id": model_id})
    await spent(db, FLASH, "0.40")
    await scribe_in_catalogue(db)
    await spent(db, SCRIBE, "0.10")
    screen.management.answer("credits", balance(25.0, 5.5))

    answer = await screen.admin.get("/v1/admin/ai-models")

    body = answer.json()
    assert (added.status_code, answer.status_code) == (201, 200)
    assert body["provider"] == {
        "provider": "openrouter", "key_configured": True, "key_hint": "…9f2c",
        "credits": {"total": 25.0, "used": 5.5, "remaining": 19.5}, "source": "backend",
        "sync_error": None,
    }  # fmt: skip
    model = next(item for item in body["models"] if item["id"] == model_id)
    assert (model["id"], model["enabled"], model["is_default"], model["tier"]) == (
        "google-gemini-3-8-flash", True, True, "standard",
    )  # fmt: skip
    assert (model["price_output_per_m"], model["month_spend"], model["month_requests"]) == (
        4.125, 0.4, 1,
    )  # fmt: skip
    spend = body["spend"]
    assert spend["month"] == 0.5
    scribe = next(item for item in body["models"] if item["id"] == "elevenlabs-scribe-v2")
    assert (scribe["month_spend"], scribe["month_requests"]) == (0.1, 1)
    assert spend["outside_catalogue"] == {"spend": 0.0, "requests": 0}
    assert len(spend["daily"]) == 30
    assert spend["daily"][-1]["cost"] == spend["today"] == 0.5
    assert {
        "role": "leo",
        "model_id": "google-gemini-3-8-flash",
        "fallback_model_id": None,
        "temperature": None,
    } in body["defaults"]


async def test_the_operator_sets_leos_temperature_and_a_new_model_keeps_it(
    screen: ScreenBench,
) -> None:
    screen.openrouter.answer("models", openrouter_list(entry(FLASH, image=True)))
    added = await screen.admin.post("/v1/admin/ai-models", json={"openrouter_id": FLASH})
    model_id = added.json()["id"]
    await screen.admin.patch(f"/v1/admin/ai-models/{model_id}", json={"enabled": True})
    leo = "/v1/admin/ai-models/defaults/leo"
    early = await screen.admin.put(f"{leo}/temperature", json={"temperature": 0.4})
    await screen.admin.put(leo, json={"model_id": model_id})

    tuned = await screen.admin.put(f"{leo}/temperature", json={"temperature": 0.355})
    kept = await screen.admin.put(leo, json={"model_id": model_id})
    other = await screen.admin.put(
        "/v1/admin/ai-models/defaults/transcript/temperature", json={"temperature": 0.2}
    )
    too_hot = await screen.admin.put(f"{leo}/temperature", json={"temperature": 2.5})
    restored = await screen.admin.put(f"{leo}/temperature", json={"temperature": None})

    assert (early.status_code, early.json()["error"]["code"]) == (409, "role_has_no_default")
    assert (tuned.status_code, tuned.json()["temperature"]) == (200, 0.36)
    assert kept.json()["temperature"] == 0.36
    assert (other.status_code, other.json()["error"]["code"]) == (422, "temperature_not_tunable")
    assert too_hot.status_code == 422
    assert (restored.status_code, restored.json()["temperature"]) == (200, None)


async def test_the_operator_connects_a_token_and_the_screen_reads_its_balance(
    screen: ScreenBench,
) -> None:
    screen.management.answer("key", httpx.Response(200, json={"data": {}}))
    screen.management.answer("credits", balance(40.0, 4.0))
    screen.management.answer("credits", balance(40.0, 4.0))

    answer = await screen.admin.put(
        "/v1/admin/ai-models/provider", json={"api_key": "sk-or-v1-new-0123456789abcdef"}
    )

    assert answer.status_code == 200, answer.text
    provider = answer.json()
    assert (provider["key_configured"], provider["key_hint"]) == (True, "…cdef")
    assert provider["credits"] == {"total": 40.0, "used": 4.0, "remaining": 36.0}


async def test_a_key_openrouter_refuses_is_not_kept(screen: ScreenBench) -> None:
    screen.management.answer("key", httpx.Response(401, json={"error": {"code": 401}}))

    refused = await screen.admin.put(
        "/v1/admin/ai-models/provider", json={"api_key": "sk-proj-not-an-openrouter-key"}
    )

    assert (refused.status_code, refused.json()["error"]["code"]) == (
        422,
        "openrouter_key_invalid",
    )


async def test_each_refusal_has_its_code_and_status(screen: ScreenBench) -> None:
    screen.openrouter.answer("models", openrouter_list(entry(FLASH)))
    screen.openrouter.answer("models", openrouter_list(entry(FLASH)))
    first = await screen.admin.post("/v1/admin/ai-models", json={"openrouter_id": FLASH})
    model_id = first.json()["id"]

    again = await screen.admin.post("/v1/admin/ai-models", json={"openrouter_id": FLASH})
    off_default = await screen.admin.put(
        "/v1/admin/ai-models/defaults/leo", json={"model_id": model_id}
    )
    missing = await screen.admin.patch("/v1/admin/ai-models/nope", json={"enabled": True})
    no_proposal = await screen.admin.post(
        f"/v1/admin/ai-models/{model_id}/tier", json={"decision": "confirm"}
    )
    retired = await screen.admin.delete(f"/v1/admin/ai-models/{model_id}")
    anonymous = await screen.anonymous.get("/v1/admin/ai-models")

    found = [
        (reply.status_code, reply.json()["error"]["code"])
        for reply in (again, off_default, missing, no_proposal)
    ]
    assert found == [
        (409, "model_already_listed"),
        (422, "model_disabled"),
        (404, "model_not_found"),
        (409, "no_tier_proposal"),
    ]
    assert retired.status_code == 204
    assert (anonymous.status_code, anonymous.json()["error"]["code"]) == (
        401,
        "admin_sign_in_required",
    )


async def test_the_check_times_a_fresh_balance_and_names_a_failure(screen: ScreenBench) -> None:
    screen.management.answer("credits", balance(10.0, 1.0))
    screen.management.answer("credits", httpx.Response(502))

    working = (await screen.admin.post("/v1/admin/ai-models/check")).json()
    failing = (await screen.admin.post("/v1/admin/ai-models/check")).json()

    assert (working["ok"], working["code"], working["provider"]["credits"]["remaining"]) == (
        True,
        None,
        9.0,
    )
    assert working["latency_ms"] is not None
    assert (failing["ok"], failing["code"], failing["latency_ms"]) == (
        False,
        "openrouter_unreachable",
        None,
    )
    assert failing["provider"]["sync_error"] == "openrouter_unreachable"


async def test_the_months_tokens_requests_and_forecast_come_from_f6(
    screen: ScreenBench, db: DatabaseAccess
) -> None:
    await spent(db, FLASH, "0.70")
    screen.management.answer("credits", balance(1.0, 0.0))

    spend = (await screen.admin.get("/v1/admin/ai-models")).json()["spend"]

    assert (spend["tokens_in_month"], spend["tokens_out_month"], spend["requests_month"]) == (
        1000,
        200,
        1,
    )
    assert spend["forecast_month"] >= spend["month"] == 0.7


async def test_leos_voice_has_its_own_line_apart_from_outside_spend(
    screen: ScreenBench, db: DatabaseAccess
) -> None:
    await spent(db, "gemini-3.8-live", "0.03", use=("google", "capture.voice"))
    await spent(db, "maker/reader", "0.02", use=("openrouter", "files.read"))
    screen.management.answer("credits", balance(25.0, 5.5))

    answer = await screen.admin.get("/v1/admin/ai-models")

    spend = answer.json()["spend"]
    assert spend["leo_voice"] == {"spend": 0.03, "minutes": 1}
    assert spend["outside_catalogue"] == {"spend": 0.02, "requests": 1}
    assert spend["month"] == 0.05
