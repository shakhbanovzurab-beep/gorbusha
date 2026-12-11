"""The admin picks Leo's and the meetings' models from OpenRouter's own lists (ADR 0074)."""

from collections.abc import AsyncIterator

import pytest_asyncio

from tests.features.studio.ai_models_bench import FLASH, SCRIBE, ScreenBench, screen_bench
from tests.features.studio.catalogue_bench import entry, openrouter_list
from tests.harness.database_access import DatabaseAccess


@pytest_asyncio.fixture
async def screen(db: DatabaseAccess) -> AsyncIterator[ScreenBench]:
    """The screen's routes over the slot."""
    async with screen_bench(db) as bench:
        yield bench


async def test_the_picker_lists_openrouters_text_models_by_name(screen: ScreenBench) -> None:
    scribe = {
        **entry(SCRIBE),
        "architecture": {"input_modalities": ["audio"], "output_modalities": ["transcription"]},
    }
    painter = {
        **entry("maker/painter"),
        "architecture": {"input_modalities": ["text"], "output_modalities": ["image"]},
    }
    screen.openrouter.answer(
        "models", openrouter_list(entry("maker/zeta"), entry(FLASH, image=True), painter, scribe)
    )

    screen.openrouter.answer(
        "models", openrouter_list(entry("maker/zeta"), entry(FLASH, image=True), painter, scribe)
    )

    answer = await screen.admin.get("/v1/admin/ai-models/openrouter")
    refused = await screen.anonymous.get("/v1/admin/ai-models/openrouter")
    heard = await screen.admin.get("/v1/admin/ai-models/openrouter?output=transcription")

    assert answer.status_code == 200, answer.text
    assert [(item["openrouter_id"], item["vision"]) for item in answer.json()] == [
        (FLASH, True),
        ("maker/zeta", False),
    ]
    assert heard.status_code == 200, heard.text
    assert [item["openrouter_id"] for item in heard.json()] == [SCRIBE]
    assert refused.status_code == 401
