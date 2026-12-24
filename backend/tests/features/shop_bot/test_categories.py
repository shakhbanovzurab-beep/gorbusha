"""The store's catalogue uses its platform categories and hides suppliers."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.features.catalog.contracts.open import OpenProduct
from gorbusha.features.inventory.contracts.assortment import StorefrontCategory, StorefrontProduct
from gorbusha.features.shop_bot.contracts.bot import BotUser
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.shop_bot.support import Step, labels, onboard, showcase, submit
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
    keyboard = sc.sender.keyboards[-1]
    assert "Смартфоны" in labels(keyboard)
    assert "Аксессуары" in labels(keyboard)
    assert "Категории" in sc.sender.edited[-1][1]
    case_data = next(
        button.data for row in keyboard for button in row if button.text == "Аксессуары"
    )
    assert case_data is not None
    await submit(sc, Step(701, buyer, next_id + 1, callback=case_data, message_id=1))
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


async def test_nested_store_categories_keep_hierarchy_and_the_parent_s_own_products(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    apple = StorefrontCategory(uuid.uuid4(), "Apple", None)
    iphone = StorefrontCategory(uuid.uuid4(), "iPhone", apple.id)
    iphone_18 = StorefrontCategory(uuid.uuid4(), "iPhone 18", iphone.id)
    macbook = StorefrontCategory(uuid.uuid4(), "MacBook", apple.id)
    samsung = StorefrontCategory(uuid.uuid4(), "Samsung", None)
    galaxy = StorefrontCategory(uuid.uuid4(), "Galaxy S", samsung.id)
    phone = StorefrontProduct(
        "p1", "A-1", "iPhone 18 Pro", "iPhone 18", Decimal("1000"), 5, Decimal("700")
    )
    laptop = StorefrontProduct(
        "p2", "A-2", "MacBook Air", "MacBook", Decimal("2000"), 2, Decimal("1500")
    )
    galaxy_phone = StorefrontProduct(
        "p3", "A-3", "Galaxy S26", "Galaxy S", Decimal("900"), 4, Decimal("600")
    )
    parent_only = StorefrontProduct(
        "p4", "A-4", "Apple Care", "Apple", Decimal("300"), 2, Decimal("100")
    )
    sc = await showcase(
        db,
        products=(phone, laptop, galaxy_phone, parent_only),
        categories=(apple, iphone, iphone_18, macbook, samsung, galaxy),
    )
    buyer = BotUser(704, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)

    await submit(sc, Step(704, buyer, next_id, callback="catalog", message_id=1))
    root = sc.sender.keyboards[-1]
    assert labels(root) == [
        "Apple ▸",
        "Samsung ▸",
        "Все товары",
        "← Назад",
        "Поиск",
        "Корзина",
    ]
    assert [len(row) for row in root] == [2, 2, 2]

    apple_data = next(button.data for row in root for button in row if button.text == "Apple ▸")
    assert apple_data is not None
    await submit(sc, Step(704, buyer, next_id + 1, callback=apple_data, message_id=1))
    apple_screen = sc.sender.keyboards[-1]
    assert "Apple" in sc.sender.edited[-1][1]
    assert "Подкатегории и товары:" in sc.sender.edited[-1][1]
    own = next(label for label in labels(apple_screen) if "Apple Care" in label)
    assert labels(apple_screen) == [
        "iPhone ▸",
        "MacBook",
        "Цена ↓",
        "Цена ↑",
        own,
        "Корзина",
        "Поиск",
        "← Назад",
    ]
    assert all(
        product not in "\n".join(labels(apple_screen))
        for product in ("iPhone 18 Pro", "MacBook Air")
    )

    await submit(sc, Step(704, buyer, next_id + 2, callback=f"cat:{iphone.id}", message_id=1))
    iphone_screen = sc.sender.keyboards[-1]
    assert labels(iphone_screen) == [
        "iPhone 18",
        "Корзина",
        "Поиск",
        "← Назад",
    ]
    assert "MacBook" not in labels(iphone_screen)
    await submit(sc, Step(704, buyer, next_id + 3, callback=f"cat:{iphone_18.id}", message_id=1))
    leaf = labels(sc.sender.keyboards[-1])
    assert any("iPhone 18 Pro" in label for label in leaf)
    assert all("MacBook" not in label for label in leaf)
    back = next(
        button.data for row in sc.sender.keyboards[-1] for button in row if button.text == "← Назад"
    )
    assert back == f"cat:{iphone.id}"

    apple_renamed = StorefrontCategory(apple.id, "Apple Inc", None)
    xiaomi = StorefrontCategory(uuid.uuid4(), "Xiaomi", None)
    assert sc.assortment is not None
    sc.assortment.set_categories(
        (apple_renamed, iphone, iphone_18, macbook, samsung, galaxy, xiaomi)
    )
    await submit(sc, Step(704, buyer, next_id + 4, callback="catalog", message_id=1))
    assert "Apple Inc ▸" in labels(sc.sender.keyboards[-1])
    assert "Xiaomi" in labels(sc.sender.keyboards[-1])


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
