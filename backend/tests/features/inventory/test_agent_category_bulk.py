"""Leo deletes many store categories through one planned batch and one card."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from gorbusha.core.agent_tools.previews import render_preview
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.features.agent.application.action_execution import ending_event
from gorbusha.features.agent.application.paused_runs import action_note
from gorbusha.features.agent.domain.action_items import ActionItem, ItemState
from gorbusha.features.agent.domain.actions import ActionEvent, ActionStatus
from gorbusha.features.agent.infrastructure.run_records import AgentActionRecord
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.channels.agent_category_bulk_words import (
    DELETE_CATEGORIES_WORDING,
)
from gorbusha.features.inventory.channels.agent_category_specs import DeleteCategory
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_bulk_delete_plans_one_card_and_returns_one_result_per_category(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    parent = await categories.create(store, "Parent")
    await categories.create(store, "Child", parent.id)
    await categories.create(store, "Empty")
    await products(db).create_manual(
        store,
        ManualDraft(
            sku="B-1",
            name="Phone",
            category="Child",
            purchase_price=Decimal("100"),
            stock=1,
        ),
    )
    tools, call = Tools(db), context(user, store)
    delete = tools.write("inventory.delete_category")

    planned = await delete.plan(DeleteCategory(names=["parent", "Child", "Empty"]), call)

    assert isinstance(planned, PlannedEffect)
    assert planned.data["bulk"] is True
    assert (planned.data["count"], planned.data["goods"]) == (3, 1)
    preview = await delete.preview(planned, call)
    assert preview.key == DELETE_CATEGORIES_WORDING.key
    assert preview.params == {"count": 3, "goods": 1, "names": "Parent\nChild\nEmpty"}
    rendered = render_preview(DELETE_CATEGORIES_WORDING, preview, "en")
    assert rendered.title == "Delete 3 categories and all their subcategories"
    assert rendered.body == "Parent\nChild\nEmpty"

    result = await delete.execute(planned, call, "bulk:1")

    assert result.output is not None
    assert (result.output.requested, result.output.succeeded, result.output.failed) == (3, 3, 0)
    assert [item.status for item in result.output.items] == ["succeeded"] * 3
    assert result.output.items[1].detail["covered_by"] == "Parent"
    assert await categories.list(store) == ()
    page = await products(db).list(store, AssortmentFilters(limit=200))
    assert all(item.category == "" for item in page.items)


async def test_bulk_delete_reports_a_partial_failure_per_category(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    await categories.create(store, "Alpha")
    await categories.create(store, "Beta")
    tools, call = Tools(db), context(user, store)
    delete = tools.write("inventory.delete_category")
    planned = await delete.plan(DeleteCategory(names=["Alpha", "Beta"]), call)
    assert isinstance(planned, PlannedEffect)
    await categories.delete(store, "Beta")

    result = await delete.execute(planned, call, "bulk:partial")

    assert result.output is not None
    assert (result.output.requested, result.output.succeeded, result.output.failed) == (2, 1, 1)
    failed = result.output.items[1]
    assert (failed.key, failed.status, failed.code) == ("Beta", "failed", "not_found")
    assert {item.name for item in await categories.list(store)} == set()
    item = ActionItem(
        tool="inventory.delete_category", targets=("category:Alpha",), plan={},
        fields=(), preview_key="agent.inventory.categories_delete", preview_params={},
        reversibility="irreversible", state=ItemState.SUCCEEDED,
        output=result.output.model_dump(mode="json"),
    )  # fmt: skip
    record = AgentActionRecord(
        id=uuid4(), user_id=uuid4(), origin="turn", nonce="n", items=[item.stored()],
        status=ActionStatus.PARTIALLY_SUCCEEDED.value, expires_at=datetime.now(UTC),
    )  # fmt: skip
    assert ending_event([item]) is ActionEvent.SUCCEED_PARTLY
    note = action_note(record)
    assert "2 requested, 1 succeeded, 1 failed" in note
    assert "Beta (not_found)" in note


async def test_a_large_bulk_delete_keeps_the_ledger_outcome_within_its_bound(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    names = [
        f"{index:02d} " + "very long category name for the bulk deletion test " + "x" * 30
        for index in range(70)
    ]
    for name in names:
        await categories.create(store, name)
    tools, call = Tools(db), context(user, store)
    delete = tools.write("inventory.delete_category")
    planned = await delete.plan(DeleteCategory(names=names), call)
    assert isinstance(planned, PlannedEffect)

    result = await delete.execute(planned, call, "bulk:large")
    [stored] = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT pg_column_size(outcome) AS size FROM effect_keys"
        " WHERE scope = 'agent.action_items' AND key = 'bulk:large'",
    )
    replayed = await delete.execute(planned, call, "bulk:large")

    assert result.output is not None
    assert (result.output.requested, result.output.succeeded, result.output.failed) == (70, 70, 0)
    assert len(result.output.items) == 70
    assert stored["size"] <= 8192
    assert replayed.output is not None
    assert (replayed.output.requested, replayed.output.succeeded, replayed.output.failed) == (
        70,
        70,
        0,
    )
    assert len(replayed.output.items) < 70
    assert await categories.list(store) == ()


async def test_bulk_delete_validates_the_batch_and_keeps_the_single_form(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    tools, call = Tools(db), context(user, store)
    delete = tools.write("inventory.delete_category")

    missing = await delete.plan(DeleteCategory(names=["Unknown"]), call)

    assert isinstance(missing, ToolError)
    assert missing.code is ToolErrorCode.NOT_FOUND
    with pytest.raises(ValidationError):
        DeleteCategory(name="One", names=["Other"])
    with pytest.raises(ValidationError):
        DeleteCategory()
