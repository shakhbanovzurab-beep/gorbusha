"""Leo builds variable-depth taxonomies and files 1306 goods by server-side rules."""

import json
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime

from gorbusha.core.agent_tools.previews import render_preview
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.idempotency.records import OUTCOME_MAX_BYTES
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.taxonomy_plan import match_rules
from gorbusha.features.inventory.channels.agent_goods_specs import ListGoods
from gorbusha.features.inventory.channels.agent_taxonomy_specs import (
    BuildTaxonomy,
    TaxonomyOverride,
    TaxonomyRule,
)
from gorbusha.features.inventory.channels.agent_taxonomy_words import TAXONOMY_WORDING
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.database_access import DatabaseAccess

SHAPES = (
    ("Apple iPhone {n}", "iPhone"),
    ("Samsung Galaxy {n}", "Galaxy"),
    ("Xiaomi Redmi {n}", "Redmi"),
    ("Apple MacBook {n}", "MacBook"),
    ("Lenovo ThinkPad {n}", "ThinkPad"),
    ("Apple AirPods {n}", "AirPods"),
    ("Sony Headphones {n}", "Headphones"),
    ("Silicone cover {n}", "Cases"),
    ("Generic phone {n}", "OtherPhone"),
)


def rules_of() -> list[TaxonomyRule]:
    def rule(leaf: str, *words: str) -> TaxonomyRule:
        middle = {
            "iPhone": "Phones",
            "Galaxy": "Phones",
            "Redmi": "Phones",
            "OtherPhone": "Phones",
            "MacBook": "Laptops",
            "ThinkPad": "Laptops",
            "OtherLaptop": "Laptops",
            "AirPods": "Audio",
            "Headphones": "Audio",
            "OtherAudio": "Audio",
            "Cases": "Accessories",
        }[leaf]
        return TaxonomyRule(path=["Electronics", middle, leaf], keywords=list(words))

    return [
        rule("iPhone", "iphone"),
        rule("Galaxy", "samsung", "galaxy"),
        rule("Redmi", "xiaomi", "redmi"),
        rule("MacBook", "macbook"),
        rule("ThinkPad", "thinkpad", "lenovo"),
        rule("AirPods", "airpods"),
        rule("Headphones", "headphones", "sony"),
        rule("Cases", "silicone", "cover", "case"),
        # Не «phone»: это слово есть и в iPhone, и раскладка ждала бы проверки пересечения.
        rule("OtherPhone", "generic", "a-1"),
    ]


async def seed_goods(db: DatabaseAccess, store: uuid.UUID) -> None:
    now = datetime.now(UTC)
    rows = []
    for index in range(1_305):
        name, _ = SHAPES[index % len(SHAPES)]
        rows.append(
            StoreProduct(
                id=uuid.uuid4(),
                org_id=store,
                product_id=None,
                sku=f"T-{index:05d}",
                name=name.format(n=index),
                supplier_name="Склад",
                category="",
                memory="",
                color="",
                country="",
                stock_adjustment=1,
                manual=True,
                created_at=now,
                updated_at=now,
            )
        )
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        session.add_all(rows)


async def test_building_a_three_level_taxonomy_files_1306_goods_in_one_action(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    await seed_goods(db, store)
    tools, call = Tools(db), context(user, store)

    started = time.monotonic()
    compact = await tools.read("inventory.products").run(ListGoods(view="compact"), call)
    taxonomy = tools.write("inventory.build_taxonomy")
    planned = await taxonomy.plan(BuildTaxonomy(rules=rules_of()), call)
    assert isinstance(planned, PlannedEffect)
    preview = await taxonomy.preview(planned, call)
    result = await taxonomy.execute(planned, call, "taxonomy:1306")
    elapsed = time.monotonic() - started

    assert compact.output is not None
    assert compact.output.total == 1_306
    assert compact.output.compact is not None
    assert len(compact.output.compact.splitlines()) == 1_306
    assert estimate_tokens(compact.output.compact) <= 24_000
    assert preview.key == TAXONOMY_WORDING.key
    assert render_preview(TAXONOMY_WORDING, preview, "en").title == (
        "Build category tree: 14 categories, 1306 goods"
    )
    assert result.output is not None
    assert (result.output.goods_total, result.output.goods_assigned) == (1_306, 1_306)
    assert result.output.unmatched_count == 0
    assert result.output.verified is True
    assert result.output.changed is True
    assert result.output.categories_created == 14
    assert elapsed < 60

    categories = await category_service(db).list(store)
    by_id = {item.id: item for item in categories}
    depth = {}
    for item in categories:
        chain = [item.name]
        parent = item.parent_id
        while parent is not None:
            parent_item = by_id[parent]
            chain.append(parent_item.name)
            parent = parent_item.parent_id
        depth[item.name] = len(chain)
    leaves = {name for name, value in depth.items() if value == 3}
    assert len(categories) == 14
    assert len(leaves) == 9
    page = await products(db).list(store, AssortmentFilters(limit=200))
    all_items = await products(db).assortment(store)
    assert len(all_items) == 1_306
    assert all(item.category in leaves for item in all_items)
    assert page.totals.count == 1_306
    replayed = await taxonomy.execute(planned, call, "taxonomy:1306")
    assert replayed.output is not None
    assert replayed.output.verified is True
    assert len(await category_service(db).list(store)) == 14
    again = await taxonomy.execute(planned, call, "taxonomy:1306:again")
    assert again.output is not None
    assert (again.output.verified, again.output.changed) == (True, False)


async def test_compact_products_ignores_the_cursor_and_limit(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    await seed_goods(db, store)
    tools, call = Tools(db), context(user, store)

    compact = await tools.read("inventory.products").run(
        ListGoods(view="compact", cursor="not-a-cursor", limit=1), call
    )

    assert compact.error is None
    assert compact.output is not None
    assert compact.output.total == 1_306
    assert compact.output.next_cursor is None
    assert compact.output.compact is not None
    assert len(compact.output.compact.splitlines()) == 1_306


async def test_taxonomy_refines_unmatched_goods_incrementally(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    now = datetime.now(UTC)
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        session.add(
            StoreProduct(
                id=uuid.uuid4(), org_id=store, product_id=None, sku="B-2", name="Case",
                supplier_name="Склад", category="", stock_adjustment=1, manual=True,
                created_at=now, updated_at=now,
            )
        )  # fmt: skip
    tools, call = Tools(db), context(user, store)
    taxonomy = tools.write("inventory.build_taxonomy")

    first = BuildTaxonomy(
        rules=[TaxonomyRule(path=["Электроника", "Смартфоны", "Телефоны"], keywords=["phone"])]
    )
    planned = await taxonomy.plan(first, call)
    assert isinstance(planned, PlannedEffect)
    partial = await taxonomy.execute(planned, call, "taxonomy:incremental:1")
    assert partial.output is not None
    assert partial.output.goods_total == 2
    assert partial.output.goods_assigned == 1
    assert partial.output.unmatched_count == 1
    assert "Case" in partial.output.unmatched_text
    assert partial.output.verified is False

    second = BuildTaxonomy(
        rules=[TaxonomyRule(path=["Электроника", "Аксессуары", "Чехлы"], keywords=["case"])]
    )
    planned = await taxonomy.plan(second, call)
    assert isinstance(planned, PlannedEffect)
    done = await taxonomy.execute(planned, call, "taxonomy:incremental:2")
    assert done.output is not None
    assert done.output.goods_total == 2
    assert done.output.goods_assigned == 2
    assert done.output.unmatched_count == 0
    assert done.output.verified is True
    categories = await category_service(db).list(store)
    leaves = {item.name for item in categories if item.name in {"Телефоны", "Чехлы"}}
    all_items = await products(db).assortment(store)
    assert {item.category for item in all_items} == leaves


async def test_taxonomy_explains_duplicate_category_names(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    tools, call = Tools(db), context(user, store)
    taxonomy = tools.write("inventory.build_taxonomy")

    repeated = await taxonomy.plan(
        BuildTaxonomy(rules=[TaxonomyRule(path=["Phones", "Honor", "Honor"], keywords=["phone"])]),
        call,
    )
    assert isinstance(repeated, ToolError)
    assert repeated.code is ToolErrorCode.INVALID_ARGUMENTS
    assert "repeated" in str(repeated.params["problem"])
    assert "Honor" in str(repeated.params["problem"])

    shared = await taxonomy.plan(
        BuildTaxonomy(
            rules=[
                TaxonomyRule(path=["Phones", "Apple", "iPhone"], keywords=["phone"]),
                TaxonomyRule(path=["Laptops", "Apple", "MacBook"], keywords=["phone"]),
            ]
        ),
        call,
    )
    assert isinstance(shared, ToolError)
    assert shared.code is ToolErrorCode.INVALID_ARGUMENTS
    assert "one parent" in str(shared.params["problem"])
    assert "unique name" in str(shared.params["problem"])
    assert "shared top" not in str(shared.params["problem"])

    several = await taxonomy.plan(
        BuildTaxonomy(
            rules=[
                TaxonomyRule(path=["Electronics", "iPad", "iPad"], keywords=["tablet"]),
                TaxonomyRule(path=["Electronics", "iPhone", "Phone"], keywords=["phone"]),
                TaxonomyRule(path=["Electronics", "Pixel", "Phone"], keywords=["pixel"]),
            ]
        ),
        call,
    )
    assert isinstance(several, ToolError)
    assert several.code is ToolErrorCode.INVALID_ARGUMENTS
    problem = str(several.params["problem"])
    assert problem.startswith("Fix all listed category paths")
    assert "same single top-level name" not in problem
    assert "iPad" in problem
    assert "Phone" in problem


async def test_taxonomy_returns_unmatched_goods_and_accepts_an_override(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    tools, call = Tools(db), context(user, store)
    taxonomy = tools.write("inventory.build_taxonomy")
    partial = BuildTaxonomy(
        rules=[
            TaxonomyRule(path=["Electronics", "Phones", "iPhone"], keywords=["definitely-no-match"])
        ]
    )
    planned = await taxonomy.plan(partial, call)
    assert isinstance(planned, PlannedEffect)
    result = await taxonomy.execute(planned, call, "taxonomy:partial")

    assert result.output is not None
    assert result.output.verified is False
    assert result.output.unmatched_count == 1
    assert "A-1" in result.output.unmatched_text

    fixed = BuildTaxonomy(
        rules=partial.rules,
        overrides=[TaxonomyOverride(sku="A-1", path=["Electronics", "Phones", "OtherPhone"])],
    )
    planned_fixed = await taxonomy.plan(fixed, call)
    assert isinstance(planned_fixed, PlannedEffect)
    result_fixed = await taxonomy.execute(planned_fixed, call, "taxonomy:fixed")
    assert result_fixed.output is not None
    assert result_fixed.output.verified is True
    assert result_fixed.output.goods_assigned == 1


async def test_goods_two_categories_claim_are_named_until_they_are_filed_right(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    now = datetime.now(UTC)
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        session.add_all(
            StoreProduct(
                id=uuid.uuid4(), org_id=store, product_id=None, sku=f"C-{n}",
                name=f"Case for phone {n}", supplier_name="", category="", stock_adjustment=1,
                manual=True, created_at=now, updated_at=now,
            )
            for n in range(5)
        )  # fmt: skip
    tools, call = Tools(db), context(user, store)
    phones = TaxonomyRule(path=["Phones"], keywords=["phone"])
    cases = TaxonomyRule(path=["Cases"], keywords=["case"])

    wrong = await tools.apply(
        "inventory.build_taxonomy", BuildTaxonomy(rules=[phones, cases]), call, "overlap:1"
    )
    right = await tools.apply(
        "inventory.build_taxonomy", BuildTaxonomy(rules=[cases, phones]), call, "overlap:2"
    )
    same = await tools.apply(
        "inventory.build_taxonomy", BuildTaxonomy(rules=[cases, phones]), call, "overlap:3"
    )

    assert (wrong.verified, wrong.settled, wrong.filed) == (True, False, {"Phones": 6})
    [claimed] = wrong.overlaps
    assert (claimed.filed_in, claimed.also_fits, claimed.goods) == ("Phones", "Cases", 5)
    assert claimed.examples[0].endswith("Case for phone 0")
    assert (right.settled, right.filed) == (False, {"Cases": 5, "Phones": 1})
    assert [(o.filed_in, o.also_fits) for o in right.overlaps] == [("Cases", "Phones")]
    assert (same.settled, same.changed, same.overlaps) == (True, False, [])


def test_a_report_of_long_names_stays_inside_the_ledger_s_bound() -> None:
    goods = [
        AssortmentItem(
            id=uuid.uuid4(), product_id=None, sku=f"Ш-{n}", name="Очень длинное название " * 5,
            supplier_name="", purchase_price=None, retail_price=None, purchased=0, sold=0,
            stock_adjustment=0, stock=0, source="manual", updated_at=None,
        )
        for n in range(400)
    ]  # fmt: skip
    rules = [((f"Категория {n} " + "я" * 100,), [f"ш-{n % 10}", "назв"]) for n in range(150)]

    crowded = match_rules(goods, rules, {})
    empty = match_rules(goods, [(("Телефоны",), ["телефон"])], {})

    for match in (crowded, empty):
        report = {
            "unmatched_text": match.unmatched_text, "filed": dict(match.filed),
            "overlaps": [asdict(overlap) for overlap in match.overlaps],
        }  # fmt: skip
        assert len(json.dumps(report, ensure_ascii=False).encode()) < OUTCOME_MAX_BYTES - 500
    assert crowded.overlaps
    assert empty.unmatched_text
