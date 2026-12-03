"""The showcase conversation end to end over a store's assortment."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.open_catalog import _product, _sale_price
from gorbusha.features.catalog.domain.markup import (
    MarkupKind,
    MarkupRule,
    MarkupScope,
)
from gorbusha.features.inventory.contracts.assortment import (
    STORE_ASSORTMENT,
    StorefrontPage,
    StorefrontProduct,
)
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog, ShopProduct
from gorbusha.features.shop_bot.application.context import ShopParts
from gorbusha.features.shop_bot.application.customers import ShopCustomers
from gorbusha.features.shop_bot.application.families import details_of, family_of
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.handler import ShopHandler
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.application.screens import (
    ai_answer,
    catalog_page,
    country_flag,
    product_card,
)
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.application.settings import SettingsPatch, ShopSettingsService
from gorbusha.features.shop_bot.contracts.bot import (
    BotKeyboard,
    BotTarget,
    BotUpdate,
    BotUser,
)
from gorbusha.features.workspaces.contracts import PUBLIC_ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

PRODUCT = StorefrontProduct("p1", "A-1", "Phone", "", "phones", Decimal("1000"), 5)
SHOP_PRODUCT = ShopProduct("p1", "Phone", "A-1", "", "phones", Decimal("1000"), 5, "RUB")


@dataclass(frozen=True, slots=True)
class Step:
    chat_id: int
    user: BotUser
    update_id: int
    text: str | None = None
    phone: str | None = None
    callback: str | None = None
    message_id: int | None = None


class Assortment:
    async def storefront(self, home: object, org_id: object, **kwargs: object) -> StorefrontPage:
        del home, org_id, kwargs
        return StorefrontPage((PRODUCT,), None)

    async def by_ref(self, home: object, org_id: object, ref: str) -> StorefrontProduct | None:
        del home, org_id
        return PRODUCT if ref == "p1" else None

    async def categories(self, home: object, org_id: object) -> tuple[str, ...]:
        del home, org_id
        return ("phones",)


class Intake:
    def __init__(self) -> None:
        self.orders: list[object] = []

    async def record(self, home: object, org_id: object, order: object) -> uuid.UUID:
        del home, org_id
        self.orders.append(order)
        return uuid.uuid4()


class Sender:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []
        self.edited: list[tuple[int, str]] = []
        self.answered: list[str] = []
        self.keyboards: list[BotKeyboard] = []

    async def send(self, target: BotTarget, text: str, keyboard: BotKeyboard = ()) -> int | None:
        self.sent.append((target.chat_id, text))
        self.keyboards.append(keyboard)
        return len(self.sent)

    async def notify(self, target: BotTarget, text: str) -> None:
        self.sent.append((target.chat_id, text))

    async def edit(
        self, target: BotTarget, message_id: int, text: str, keyboard: BotKeyboard = ()
    ) -> None:
        del target, message_id
        self.edited.append((0, text))
        self.keyboards.append(keyboard)

    async def answer(self, target: BotTarget, callback_id: str, text: str | None = None) -> None:
        del target, text
        self.answered.append(callback_id)


async def test_a_store_showcase_takes_a_request_and_notifies_the_manager(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, manager = await _store(homes)
    ports = PortDirectory()
    ports.install(
        [PUBLIC_ACCOUNT_READER.bind(AccountDirectory()), STORE_ASSORTMENT.bind(Assortment())]
    )
    settings = ShopSettingsService(homes.transactions)
    await settings.write(Home.RU, store, SettingsPatch(enabled=True, manager_chat_id=str(manager)))
    intake = Intake()
    orders = ShopOrders(homes.transactions, intake=intake)
    handler = ShopHandler(
        ShopParts(
            homes.transactions,
            ports,
            settings,
            ShopCatalog(ports),
            ShopCustomers(homes.transactions),
            Carts(homes.transactions),
            orders,
            ShopSessions(homes.transactions),
            Favorites(homes.transactions),
        )
    )
    sender = Sender()
    buyer = BotUser(555, "buyer", "Иван")
    steps = (
        Step(555, buyer, 1, text="/start"),
        Step(555, buyer, 2, callback="catalog", message_id=1),
        Step(555, buyer, 3, callback="p:p1", message_id=1),
        Step(555, buyer, 4, callback="add:p1", message_id=1),
        Step(555, buyer, 5, callback="cart", message_id=1),
        Step(555, buyer, 6, callback="checkout", message_id=1),
        Step(555, buyer, 7, text="Иван"),
        Step(555, buyer, 8, phone="+79991234567"),
        Step(555, buyer, 9, text="Москва, Ленина 1"),
        Step(555, buyer, 10, callback="place", message_id=1),
    )
    for step in steps:
        await _handle(handler, sender, store, step)

    assert [button.text for row in sender.keyboards[0] for button in row] == [
        "Каталог",
        "Поиск",
        "Избранное",
        "Корзина",
        "Мои заказы",
        "Связаться",
    ]
    await _handle(handler, sender, store, Step(555, buyer, 11, callback="search", message_id=1))
    assert any("Напишите, что ищете" in text for _, text in sender.sent)
    await _handle(handler, sender, store, Step(555, buyer, 12, callback="categories", message_id=1))
    assert any("Каталог" in text for _, text in sender.edited)
    assert any("Другое" in button.text for row in sender.keyboards[-1] for button in row)
    await _handle(handler, sender, store, Step(555, buyer, 16, callback="fam:0", message_id=1))
    assert any("Другое" in text for _, text in sender.edited)
    await _handle(handler, sender, store, Step(555, buyer, 13, callback="fav:+:p1", message_id=1))
    assert any("В избранном" in button.text for row in sender.keyboards[-1] for button in row)
    await _handle(handler, sender, store, Step(555, buyer, 14, callback="favorites", message_id=1))
    assert any("Избранное" in text for _, text in sender.edited)
    await _handle(handler, sender, store, Step(555, buyer, 15, callback="fav:-:p1", message_id=1))
    assert any("В избранное" in button.text for row in sender.keyboards[-1] for button in row)

    page = await orders.list(Home.RU, store)
    order = page.items[0]
    assert order.status == "new"
    assert order.total == Decimal("1000")
    assert len(intake.orders) == 1
    assert any(chat == manager and "Phone" in text for chat, text in sender.sent)

    await _handle(
        handler,
        sender,
        store,
        Step(
            manager,
            BotUser(manager, "manager", "Менеджер"),
            11,
            callback=f"m:{order.id}:confirmed",
            message_id=50,
        ),
    )
    changed = await orders.get(Home.RU, store, order.id)
    assert changed.status == "confirmed"
    assert any("в работе" in text for _, text in sender.sent)


class FakeAi:
    async def chat(self, context: object, route: ModelRoute, request: object) -> object:
        del context, request
        return SimpleNamespace(text="Рекомендую Phone за 1000 рублей.")


async def test_the_ai_assistant_asks_for_consent_and_answers(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, manager = await _store(homes)
    ports = PortDirectory()
    ports.install(
        [PUBLIC_ACCOUNT_READER.bind(AccountDirectory()), STORE_ASSORTMENT.bind(Assortment())]
    )
    settings = ShopSettingsService(homes.transactions)
    await settings.write(Home.RU, store, SettingsPatch(enabled=True, manager_chat_id=str(manager)))
    assistant = ShopAssistant(
        cast("AiProviders", FakeAi()),
        ModelRoute(ModelRef(Provider.OPENROUTER, "test-model")),
    )
    handler = ShopHandler(
        ShopParts(
            homes.transactions,
            ports,
            settings,
            ShopCatalog(ports),
            ShopCustomers(homes.transactions),
            Carts(homes.transactions),
            ShopOrders(homes.transactions),
            ShopSessions(homes.transactions),
            Favorites(homes.transactions),
            assistant,
        )
    )
    sender = Sender()
    buyer = BotUser(556, "buyer", "Иван")
    await _handle(handler, sender, store, Step(556, buyer, 1, callback="ai", message_id=1))
    assert any("Ассистент" in text for _, text in sender.edited)
    await _handle(handler, sender, store, Step(556, buyer, 2, callback="ai:yes", message_id=1))
    await _handle(handler, sender, store, Step(556, buyer, 3, text="телефон до 2000"))
    assert any("Рекомендую Phone" in text for _, text in sender.sent + sender.edited)


async def _store(homes: DatabaseAccess) -> tuple[uuid.UUID, int]:
    user, store = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
        session.add(
            Organization(
                id=store,
                slug=f"store-{store.hex[:8]}",
                name="ТехноМир",
                kind=AccountKind.STORE.value,
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=store,
                user_id=user,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
    return store, 999_000_001


def test_the_classifier_names_the_model_line_and_its_details() -> None:
    product = ShopProduct(
        "p2", "iPhone 16 Pro 256Gb Desert", "A-2", "Apple", "phones", Decimal("1000"), 5, "RUB"
    )

    assert family_of(product) == "iPhone 16 Pro"
    details = details_of(product)
    assert details.model == "iPhone 16 Pro"
    assert details.storage == "256 Гб"
    assert details.color == "Desert"

    unnamed = ShopProduct(
        "p3", "Apple iPhone 17 Pro 512Gb Blue", "A-3", "", "phones", Decimal("1000"), 5, "RUB"
    )
    assert family_of(unnamed) == "iPhone 17 Pro"


def test_a_category_page_offers_price_sorting() -> None:
    _, keyboard = catalog_page("iPhone 18 Pro", (SHOP_PRODUCT,), has_next=False, show_sort=True)

    assert [button.text for button in keyboard[0]] == ["Цена ↓", "Цена ↑"]
    assert [button.data for button in keyboard[0]] == ["sort:desc", "sort:asc"]


def test_a_country_flag_renders_from_its_code() -> None:
    assert country_flag("KZ") == "🇰🇿"
    assert country_flag("AE") == "🇦🇪"
    assert country_flag("") == ""

    product = ShopProduct(
        "p4",
        "iPhone 18 Pro 512Gb Silver",
        "A-4",
        "Apple",
        "phones",
        Decimal("133450"),
        5,
        "RUB",
        model="iPhone 18 Pro",
        storage="512 Гб",
        color="Silver",
        countries=("JP", "IN"),
    )
    text, keyboard = product_card(product)
    assert "Страны: 🇯🇵 JP, 🇮🇳 IN" in text
    assert [button.data for button in keyboard[0]] == ["co:p4:JP", "co:p4:IN"]
    assert keyboard[1][0].data == "add:p4"

    selected, selected_keyboard = product_card(product, selected_country="JP")
    assert "Страна: 🇯🇵 JP" in selected
    assert [button.data for button in selected_keyboard[0]] == ["co:p4:JP", "co:p4:IN"]
    assert selected_keyboard[1][0].data == "add:p4:JP"

    row = SimpleNamespace(
        catalog_product_id="p5",
        sku="BASE",
        name="iPhone 18 Pro 256Gb Silver",
        brand="Apple",
        sale_price=Decimal("101800"),
        currency="RUB",
        stock=769,
        supplier_id="s1",
        supplier_name="ТехноМир",
        updated_at=datetime.now(UTC),
        category="phones",
        country=None,
        product_key="iPhone 18 Pro 256Gb Silver",
    )
    priced = _product(
        cast("Any", row),  # a row-shaped double, not a database row
        ("JP", "AE"),
        ("JP", Decimal("102510"), "RUB", 53, "JP-SKU", None),
    )
    assert (priced.price, priced.stock, priced.country, priced.sku) == (
        Decimal("102510"),
        53,
        "JP",
        "JP-SKU",
    )
    rule = MarkupRule(
        uuid.uuid4(),
        MarkupScope.ALL,
        "all",
        MarkupKind.PERCENT,
        Decimal("20"),
        active=True,
        priority=0,
    )
    assert _sale_price(
        cast("Any", row),
        ("JP", Decimal("102510"), "RUB", 53, "JP-SKU", None),
        (rule,),
        None,
    ) == Decimal("123012")


def test_a_product_card_temporarily_marks_the_button_added() -> None:
    _, keyboard = product_card(SHOP_PRODUCT, added=True)

    assert [button.text for row in keyboard for button in row] == [
        "Добавлено",
        "В избранное",
        "← Назад",
    ]


def test_the_assistant_answer_renders_markdown_as_telegram_html() -> None:
    text, _ = ai_answer("**MacBook Air** — 100 000 ₽ 🔥", ())

    assert text == "<b>MacBook Air</b> — 100 000 ₽"
    assert "**" not in text


async def _handle(
    handler: ShopHandler,
    sender: Sender,
    store: uuid.UUID,
    step: Step,
) -> None:
    update = BotUpdate(
        update_id=step.update_id,
        chat_id=step.chat_id,
        chat_type="private",
        user=step.user,
        text=step.text,
        phone=step.phone,
        callback_id=str(step.update_id) if step.callback else None,
        callback_data=step.callback,
        message_id=step.message_id,
    )
    handled = await handler.handle(Home.RU, store, update, sender)
    assert handled is True
