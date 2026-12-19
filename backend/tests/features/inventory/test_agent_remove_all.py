"""Leo removes every good from My products in one call and one card."""

import uuid
from decimal import Decimal

import pytest

from gorbusha.core.agent_tools.previews import render_preview
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.products import PurchaseSettings
from gorbusha.features.inventory.channels.agent_specs import RemoveGoods
from gorbusha.features.inventory.channels.agent_words import REMOVE_ALL_WORDING
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


def test_remove_goods_accepts_either_ids_or_all() -> None:
    with pytest.raises(ValueError, match="give either ids or all"):
        RemoveGoods()
    with pytest.raises(ValueError, match="give either ids or all"):
        RemoveGoods(ids=[uuid.uuid4()], all=True)
    assert RemoveGoods(all=True).all is True
    assert RemoveGoods(ids=[uuid.uuid4()]).all is False


async def test_leo_removes_every_good_from_my_products_in_one_action(
    db: DatabaseAccess,
) -> None:
    store, user, product = await seed(db)
    service = products(db)
    await service.set_purchase_settings(
        store, product, PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0)
    )
    for index in range(55):
        await service.create_manual(store, ManualDraft(sku=f"M-{index}", name=f"Good {index}"))
    tools, call = Tools(db), context(user, store)
    remove = tools.write("inventory.remove")

    planned = await remove.plan(RemoveGoods(all=True), call)
    assert isinstance(planned, PlannedEffect)
    preview = await remove.preview(planned, call)
    assert preview.key == REMOVE_ALL_WORDING.key
    assert preview.params["count"] == 56
    assert render_preview(REMOVE_ALL_WORDING, preview, "ru").title == (
        "Удалить все товары из «Моих товаров» (56)"
    )

    result = await remove.execute(planned, call, "remove-all:1")
    after = await service.list(store, AssortmentFilters(limit=200))

    assert result.output is not None
    assert result.output.done == 56
    assert after.items == ()
    again = await remove.plan(RemoveGoods(all=True), call)
    assert isinstance(again, ToolError)
    assert again.code is ToolErrorCode.NOT_FOUND


async def test_removing_a_bought_good_hides_it_from_my_products(db: DatabaseAccess) -> None:
    store, user, product = await seed(db)
    service = products(db)
    await service.set_purchase_settings(
        store, product, PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0)
    )
    page = await service.list(store, AssortmentFilters(limit=200))
    [bought] = page.items
    assert bought.id is not None
    tools, call = Tools(db), context(user, store)
    remove = tools.write("inventory.remove")

    planned = await remove.plan(RemoveGoods(ids=[bought.id]), call)
    assert isinstance(planned, PlannedEffect)
    result = await remove.execute(planned, call, "remove-bought:1")

    assert result.output is not None
    assert result.output.done == 1
    assert (await service.list(store, AssortmentFilters(limit=200))).items == ()


async def test_a_legacy_remove_plan_with_row_ids_still_removes(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    service = products(db)
    await service.create_manual(store, ManualDraft(sku="M-1", name="Case"))
    manual = next(item for item in await service.assortment(store) if item.sku == "M-1")
    assert manual.id is not None
    tools, call = Tools(db), context(user, store)
    planned = PlannedEffect(
        ("good:legacy",),
        {"action": "remove", "entries": [str(manual.id)], "lines": ["Case"]},
        org_id=store,
    )

    result = await tools.write("inventory.remove").execute(planned, call, "remove-legacy:1")

    assert result.output is not None
    assert result.output.done == 1
    assert all(item.sku != "M-1" for item in await service.assortment(store))
