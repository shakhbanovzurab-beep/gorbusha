"""The store's catalogue uses its platform categories and hides suppliers."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.features.catalog.contracts.open import OpenProduct
from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.contracts.bot import BotUser
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.shop_bot.support import (
    Step,
    labels,
    onboard,
    showcase,
    submit,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

PHONE = StorefrontProduct("p1", "A-1", "Phone", "Смартфоны", Decimal("1000"), 5, Decimal("700"))
CASE = StorefrontProduct("p2", "A-2", "Case", "Аксессуары", Decimal("500"), 3, Decimal("200"))


async def test_a_store_shows_its_platform_categories(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    sc = await showcase(db, products=(PHONE, CASE), categories=("Смартфоны", "Аксессуары"))
    buyer = BotUser(701, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(701, buyer, next_id, callback="catalog", message_id=1))
    buttons = labels(sc.sender.keyboards[-1])
    assert "Смартфоны" in buttons
    assert "Аксессуары" in buttons
    assert "Категории" in sc.sender.edited[-1][1]
    await submit(sc, Step(701, buyer, next_id + 1, callback="cat:1", message_id=1))
    page = sc.sender.edited[-1][1]
    buttons = labels(sc.sender.keyboards[-1])
    assert "Аксессуары" in page
    assert any("Case" in label for label in buttons)
    assert all("Phone" not in label for label in buttons)


async def test_without_categories_the_store_immediately_shows_all_products(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=(PHONE, CASE), categories=())
    buyer = BotUser(702, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(702, buyer, next_id, callback="catalog", message_id=1))
    assert "Все товары" in sc.sender.edited[-1][1]
    buttons = labels(sc.sender.keyboards[-1])
    assert any("Phone" in label for label in buttons)
    assert any("Case" in label for label in buttons)
    assert "Категории" not in buttons
    await submit(sc, Step(702, buyer, next_id + 1, callback="all", message_id=1))
    assert "Категории" not in labels(sc.sender.keyboards[-1])


async def test_a_supplier_keeps_family_lines_and_never_exposes_supplier_names(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    product = OpenProduct(
        product_id=uuid.uuid4(),
        sku="A-1",
        name="Apple iPhone 16 128Gb Black",
        brand="Apple",
        price=Decimal("1000"),
        currency="RUB",
        stock=5,
        supplier_id=uuid.uuid4(),
        supplier_name="Секретный поставщик",
        updated_at=datetime.now(UTC),
        category="phones",
    )
    sc = await showcase(
        db,
        kind=AccountKind.SUPPLIER,
        supplier_products=(product,),
        categories=("phones",),
    )
    buyer = BotUser(703, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(703, buyer, next_id, callback="catalog", message_id=1))
    assert "iPhone 16" in labels(sc.sender.keyboards[-1])
    assert "phones" not in labels(sc.sender.keyboards[-1])
    await submit(sc, Step(703, buyer, next_id + 1, callback="fam:0", message_id=1))
    buttons = labels(sc.sender.keyboards[-1])
    assert any("Apple iPhone 16 128Gb Black" in label for label in buttons)
    ref = f"p:{product.product_id}"
    await submit(sc, Step(703, buyer, next_id + 2, callback=ref, message_id=1))
    card = sc.sender.edited[-1][1]
    assert "Apple iPhone 16 128Gb Black" in card
    visible = "\n".join(
        [text for _, text in sc.sender.sent + sc.sender.edited]
        + [label for keyboard in sc.sender.keyboards for label in labels(keyboard)]
    )
    assert "Секретный поставщик" not in visible
