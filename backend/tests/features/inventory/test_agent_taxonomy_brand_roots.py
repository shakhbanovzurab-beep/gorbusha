"""Leo builds brand-root trees of any depth and reuses existing store categories."""

from decimal import Decimal

from gorbusha.core.agent_tools.results import PlannedEffect
from gorbusha.features.inventory.channels.agent_category_specs import CategoryArgs, DeleteCategory
from gorbusha.features.inventory.channels.agent_taxonomy_specs import (
    BuildTaxonomy,
    TaxonomyRule,
)
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.database_access import DatabaseAccess


async def test_brand_root_two_level_taxonomy_reuses_existing_categories(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    apple = await categories.create(store, "Apple")
    await categories.create(store, "iPhone", apple.id)
    samsung = await categories.create(store, "Samsung")
    await categories.create(store, "Galaxy S", samsung.id)
    service = products(db)
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-IP",
            name="Apple iPhone 17 Pro",
            category="iPhone",
            purchase_price=Decimal("1000"),
            stock=1,
        ),
    )
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-GS",
            name="Samsung Galaxy S25",
            category="Galaxy S",
            purchase_price=Decimal("1000"),
            stock=1,
        ),
    )
    tools, call = Tools(db), context(user, store)
    planned = await tools.write("inventory.build_taxonomy").plan(
        BuildTaxonomy(
            rules=[
                TaxonomyRule(path=["Apple", "iPhone"], keywords=["iphone", "phone"]),
                TaxonomyRule(path=["Samsung", "Galaxy S"], keywords=["galaxy"]),
            ]
        ),
        call,
    )
    assert isinstance(planned, PlannedEffect)
    result = await tools.write("inventory.build_taxonomy").execute(
        planned, call, "taxonomy:brand-roots"
    )

    assert result.output is not None
    assert (result.output.categories_created, result.output.categories_reused) == (0, 4)
    assert (result.output.goods_total, result.output.goods_assigned) == (3, 3)
    assert (result.output.unmatched_count, result.output.verified) == (0, True)
    after = await categories.list(store)
    assert {(item.name, item.parent_id) for item in after} == {
        ("Apple", None),
        ("iPhone", apple.id),
        ("Samsung", None),
        ("Galaxy S", samsung.id),
    }
    all_items = await products(db).assortment(store)
    assert {item.sku: item.category for item in all_items} == {
        "A-1": "iPhone",
        "M-IP": "iPhone",
        "M-GS": "Galaxy S",
    }
    assert "Электроника" not in {item.name for item in after}


async def test_brand_root_three_level_taxonomy_has_no_wrapper_root(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    service = products(db)
    for sku, name in (
        ("M-IP", "Apple iPhone 17 Pro"),
        ("M-MB", "Apple MacBook Air 13"),
        ("M-GS", "Samsung Galaxy S25"),
    ):
        await service.create_manual(
            store,
            ManualDraft(
                sku=sku,
                name=name,
                purchase_price=Decimal("1000"),
                stock=1,
            ),
        )
    tools, call = Tools(db), context(user, store)
    taxonomy = tools.write("inventory.build_taxonomy")
    planned = await taxonomy.plan(
        BuildTaxonomy(
            rules=[
                TaxonomyRule(path=["Apple", "iPhone", "iPhone 17 Pro"], keywords=["iphone 17"]),
                TaxonomyRule(path=["Apple", "MacBook", "MacBook Air"], keywords=["macbook air"]),
                TaxonomyRule(path=["Samsung", "Galaxy", "Galaxy S"], keywords=["galaxy"]),
                TaxonomyRule(path=["Other", "Phones", "Other Phone"], keywords=["phone"]),
            ]
        ),
        call,
    )
    assert isinstance(planned, PlannedEffect)
    result = await taxonomy.execute(planned, call, "taxonomy:brand-levels")

    assert result.output is not None
    assert (result.output.goods_total, result.output.goods_assigned) == (4, 4)
    assert (result.output.unmatched_count, result.output.verified) == (0, True)
    after = await category_service(db).list(store)
    by_id = {item.id: item for item in after}
    roots = {item.name for item in after if item.parent_id is None}
    assert roots == {"Apple", "Samsung", "Other"}
    assert "Электроника" not in {item.name for item in after}
    assert len(after) == 11
    leaves = {
        item.name
        for item in after
        if item.name in {"iPhone 17 Pro", "MacBook Air", "Galaxy S", "Other Phone"}
    }
    all_items = await products(db).assortment(store)
    assert {item.category for item in all_items} == leaves
    iphone = next(item for item in after if item.name == "iPhone 17 Pro")
    assert iphone.parent_id is not None
    parent = by_id[iphone.parent_id]
    assert parent.name == "iPhone"
    assert parent.parent_id is not None
    assert by_id[parent.parent_id].name == "Apple"


async def test_reparenting_brands_then_deleting_the_wrapper_keeps_goods_filed(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    wrapper = await categories.create(store, "Электроника")
    apple = await categories.create(store, "Apple", wrapper.id)
    await categories.create(store, "iPhone", apple.id)
    await products(db).create_manual(
        store,
        ManualDraft(
            sku="M-IP",
            name="Apple iPhone 17 Pro",
            category="iPhone",
            purchase_price=Decimal("1000"),
            stock=1,
        ),
    )
    tools, call = Tools(db), context(user, store)
    moved = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="reparent", name="Apple", parent=""),
        call,
        "flatten:reparent",
    )
    deleted = await tools.apply(
        "inventory.delete_category",
        DeleteCategory(name="Электроника"),
        call,
        "flatten:delete",
    )
    planned = await tools.write("inventory.build_taxonomy").plan(
        BuildTaxonomy(rules=[TaxonomyRule(path=["Apple", "iPhone"], keywords=["iphone", "phone"])]),
        call,
    )
    assert isinstance(planned, PlannedEffect)
    result = await tools.write("inventory.build_taxonomy").execute(planned, call, "flatten:file")

    assert (moved.name, moved.goods) == ("Apple", 0)
    assert (deleted.name, deleted.goods) == ("Электроника", 0)
    assert result.output is not None
    assert (result.output.categories_created, result.output.categories_reused) == (0, 2)
    assert (result.output.goods_assigned, result.output.verified) == (2, True)
    after = await categories.list(store)
    assert {item.name for item in after} == {"Apple", "iPhone"}
    apple_after = next(item for item in after if item.name == "Apple")
    iphone_after = next(item for item in after if item.name == "iPhone")
    assert apple_after.parent_id is None
    assert iphone_after.parent_id == apple_after.id
    all_items = await products(db).assortment(store)
    assert {item.category for item in all_items} == {"iPhone"}
