"""What a taxonomy is not sure of is named to the model, within the ledger's bound."""

import json
import uuid
from dataclasses import asdict
from datetime import UTC, datetime

from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.idempotency.records import OUTCOME_MAX_BYTES
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.application.taxonomy_plan import match_rules
from gorbusha.features.inventory.channels.agent_taxonomy_specs import (
    BuildTaxonomy,
    TaxonomyOverride,
    TaxonomyRule,
)
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import seed
from tests.harness.database_access import DatabaseAccess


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
