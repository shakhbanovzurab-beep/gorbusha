"""One rule over many of a store's goods: the server finds them and works out the prices."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.channels.agent_goods_specs import ListGoods
from gorbusha.features.inventory.channels.agent_rule_specs import GoodsRule
from gorbusha.features.inventory.channels.agent_specs import EditGoods
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.inventory.domain.repricing import PriceRule, PriceRuleKind
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from tests.features.catalog.catalog_seats import account
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.database_access import DatabaseAccess

type Row = tuple[str, str, str, str, int | None, int | None]
SHELF: tuple[Row, ...] = (
    ("CS-1", "Case for iPhone 17", "Cases", "Fit Trade", 900, 1000),
    ("CS-2", "Case for Galaxy S26", "Cases", "Fit Trade", 900, 1001),
    ("LC-1", "Leather case for iPhone 17", "Leather cases", "Hide Co", 3000, 3100),
    ("PH-1", "Apple iPhone 17", "Phones", "Fit Trade", 80000, 90000),
    ("PH-2", "Used phone", "Phones", "Fit Trade", None, None),
)


async def stock_up(db: DatabaseAccess, store: uuid.UUID, rows: Sequence[Row] = SHELF) -> None:
    """The store's manual goods, two units each."""
    now = datetime.now(UTC)
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        session.add_all(
            StoreProduct(
                id=uuid.uuid4(), org_id=store, product_id=None, sku=sku, name=name,
                supplier_name=supplier, category=category, stock_adjustment=2, manual=True,
                purchase_price=cost, retail_price=retail, created_at=now, updated_at=now,
            )
            for sku, name, category, supplier, cost, retail in rows
        )  # fmt: skip


async def nested(categories: StoreCategories, store: uuid.UUID) -> None:
    """Leather cases are a kind of cases."""
    parent = await categories.create(store, "All cases")
    for name in ("Cases", "Leather cases"):
        await categories.move(store, name, parent.id)


async def shelf(db: DatabaseAccess, store: uuid.UUID) -> dict[str, AssortmentItem]:
    return {item.sku: item for item in await products(db).assortment(store)}


async def test_a_percent_changes_every_good_of_a_category_and_its_subcategories(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    await stock_up(db, store)
    await nested(category_service(db), store)
    tools, call = Tools(db), context(user, store)
    rule = GoodsRule(categories=["all cases"], price_percent=Decimal(10), except_skus=["cs-1"])

    done = await tools.apply("inventory.edit", EditGoods(rule=rule), call, "rule:0")
    prices = {sku: item.retail_price for sku, item in (await shelf(db, store)).items()}

    assert (done.done, done.changed) == (2, True)
    assert (done.rule.matched, done.rule.skipped, done.rule.below_cost) == (2, 0, 0)
    assert done.rule.retail_value_before == 2 * (1001 + 3100)
    assert done.rule.retail_value_after == 2 * (Decimal("1101.10") + 3410)
    assert any("1001.00 → 1101.10" in line for line in done.rule.examples)
    assert (prices["CS-1"], prices["CS-2"]) == (Decimal(1000), Decimal("1101.10"))
    assert (prices["LC-1"], prices["PH-1"]) == (Decimal(3410), Decimal(90000))


async def test_a_rule_over_cost_reports_what_it_could_not_price_and_what_sells_at_a_loss(
    db: DatabaseAccess,
) -> None:
    store, user, bought = await seed(db)
    await stock_up(db, store)
    tools, call = Tools(db), context(user, store)

    loss = GoodsRule(everything=True, over_cost_percent=Decimal(-10), round_to=100)
    done = await tools.apply("inventory.edit", EditGoods(rule=loss), call, "rule:loss")
    goods = await shelf(db, store)

    assert (done.rule.matched, done.rule.skipped, done.rule.skipped_skus) == (6, 1, ["PH-2"])
    assert done.rule.below_cost == done.done == 5
    assert goods["PH-1"].retail_price == Decimal(72000)
    # Купленный товар без своих настроек получает их вместе с ценой.
    assert goods["A-1"].product_id == bought
    assert goods["A-1"].id is not None


async def test_a_rule_files_goods_by_supplier_and_words(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    await stock_up(db, store)
    tools, call = Tools(db), context(user, store)
    rule = GoodsRule(suppliers=["fit trade"], words=["CASE", "iphone"], category="iPhone cases")

    done = await tools.apply("inventory.edit", EditGoods(rule=rule), call, "rule:file")
    goods = await shelf(db, store)

    assert done.done == 1
    assert {sku for sku, item in goods.items() if item.category == "iPhone cases"} == {"CS-1"}
    assert goods["CS-1"].retail_price == Decimal(1000)


async def test_a_repeated_rule_raises_the_prices_once(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    await stock_up(db, store)
    edit, call = Tools(db).write("inventory.edit"), context(user, store)
    rule = GoodsRule(words=["iPhone 17"], price_amount=Decimal(500))
    planned = await edit.plan(EditGoods(rule=rule), call)
    assert isinstance(planned, PlannedEffect)
    card = await edit.preview(planned, call)

    first = await edit.execute(planned, call, "rule:once")
    again = await edit.execute(planned, call, "rule:once")
    other_key = await edit.execute(planned, call, "rule:other")

    assert (card.params["action"], card.params["count"]) == ("edit", 3)
    assert "CS-1 Case for iPhone 17: retail 1000.00 → 1500.00" in str(card.params["lines"])
    assert first.output == again.output
    assert other_key.output is not None
    assert other_key.output.done == 0
    assert (await shelf(db, store))["CS-1"].retail_price == Decimal(1500)


async def test_a_thousand_goods_are_one_call_and_a_short_card(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    many = [(f"N-{n:04d}", f"Cable {n}", "", "", 100, 200) for n in range(1_000)]
    await stock_up(db, store, many)
    edit, call = Tools(db).write("inventory.edit"), context(user, store)
    rule = GoodsRule(words=["cable"], price_percent=Decimal(5))
    planned = await edit.plan(EditGoods(rule=rule), call)
    assert isinstance(planned, PlannedEffect)

    card = await edit.preview(planned, call)
    result = await edit.execute(planned, call, "rule:many")

    assert card.params["count"] == 1_000
    assert str(card.params["lines"]).splitlines()[-1] == "… +960"
    assert result.output is not None
    assert result.output.done == 1_000
    after = await shelf(db, store)
    assert {after[sku].retail_price for sku, *_ in many} == {Decimal(210)}


async def test_a_rule_never_leaves_its_store(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    other, _ = await account(db, "store")
    await stock_up(db, store)
    await stock_up(db, other)
    rule = EditGoods(rule=GoodsRule(everything=True, price_percent=Decimal(50)))

    await Tools(db).apply("inventory.edit", rule, context(user, store), "rule:mine")

    assert (await shelf(db, store))["CS-1"].retail_price == Decimal(1500)
    assert (await shelf(db, other))["CS-1"].retail_price == Decimal(1000)


@pytest.mark.parametrize(
    ("filters", "named"),
    [
        ({"categories": ["Cases", "Coses"]}, "category 'Coses'"),
        ({"suppliers": ["Nobody"]}, "supplier 'Nobody'"),
        ({"words": ["case", "Dyson"]}, "these filters together"),
    ],
    ids=["category", "supplier", "words"],
)
async def test_a_name_no_good_has_refuses_the_whole_rule(
    db: DatabaseAccess, filters: dict[str, list[str]], named: str
) -> None:
    store, user, _ = await seed(db)
    await stock_up(db, store)
    edit = Tools(db).write("inventory.edit")
    rule = GoodsRule.model_validate({**filters, "price_percent": 5})

    refused = await edit.plan(EditGoods(rule=rule), context(user, store))

    assert isinstance(refused, ToolError)
    assert refused.code is ToolErrorCode.NOT_FOUND
    assert named in str(refused.params["problem"])


async def test_the_compact_list_of_a_category_holds_its_subcategories(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    await stock_up(db, store)
    await nested(category_service(db), store)
    read, call = Tools(db).read("inventory.products"), context(user, store)

    compact = await read.run(ListGoods(category="All cases", view="compact"), call)
    paged = await read.run(ListGoods(category="All cases"), call)

    assert compact.output is not None
    assert paged.output is not None
    assert compact.output.total == paged.output.total == 3


@pytest.mark.parametrize(
    "arguments",
    [
        {"price_percent": 5},
        {"everything": True, "words": ["case"], "price_percent": 5},
        {"everything": True},
        {"everything": True, "price_percent": 5, "price_amount": 100},
        {"everything": True, "price_percent": -100},
    ],
    ids=["no-filter", "all-and-filter", "no-change", "two-prices", "to-zero"],
)
def test_an_unclear_rule_is_refused(arguments: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        GoodsRule.model_validate(arguments)


def test_goods_are_edited_by_a_rule_or_by_name() -> None:
    with pytest.raises(ValidationError):
        EditGoods()


@pytest.mark.parametrize(
    ("rule", "price"),
    [
        (PriceRule(PriceRuleKind.PERCENT, Decimal("5.5")), Decimal("1056.06")),
        (PriceRule(PriceRuleKind.PERCENT, Decimal(5), Decimal(10)), Decimal(1050)),
        (PriceRule(PriceRuleKind.AMOUNT, Decimal(-1001)), None),
        (PriceRule(PriceRuleKind.OVER_COST, Decimal(25), Decimal(50)), Decimal(1150)),
    ],
    ids=["kopecks", "rounded", "never-zero", "over-cost"],
)
def test_a_price_is_counted_to_the_kopeck_or_the_asked_step(
    rule: PriceRule, price: Decimal | None
) -> None:
    item = AssortmentItem(
        id=None, product_id=None, sku="S", name="N", supplier_name="",
        purchase_price=Decimal(900), retail_price=Decimal(1001), purchased=0, sold=0,
        stock_adjustment=0, stock=1, source="manual", updated_at=None,
    )  # fmt: skip
    assert rule.price_of(item) == price
