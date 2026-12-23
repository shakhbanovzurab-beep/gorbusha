"""Shared doubles and setup for the showcase conversation tests."""

import uuid
from dataclasses import dataclass
from typing import Any, cast

from gorbusha.core.access.accounts import JobTitle
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG, OpenCatalog, OpenProduct
from gorbusha.features.inventory.contracts.assortment import (
    STORE_ASSORTMENT,
    StorefrontCategory,
    StorefrontProduct,
)
from gorbusha.features.inventory.contracts.prices import STORE_PRICES
from gorbusha.features.sales.application.open_sales import OpenSaleService
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.contracts.open import OPEN_SALES
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import ShopParts
from gorbusha.features.shop_bot.application.customers import ShopCustomers
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.handler import ShopHandler
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.application.settings import SettingsPatch, ShopSettingsService
from gorbusha.features.shop_bot.contracts.bot import BotKeyboard, BotUpdate, BotUser
from gorbusha.features.workspaces.contracts import PUBLIC_ACCOUNT_READER, AccountKind
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.shop_bot.doubles import (
    MANAGER_CHAT,
    PRODUCT,
    Assortment,
    Sender,
    Step,
    SupplierCatalog,
)
from tests.harness.database_access import DatabaseAccess

__all__ = [
    "PRODUCT",
    "Assortment",
    "Sender",
    "Showcase",
    "Step",
    "SupplierCatalog",
    "labels",
    "onboard",
    "seed_account",
    "showcase",
    "submit",
]


@dataclass
class Showcase:
    """One account's built showcase and its collaborator services."""

    account: uuid.UUID
    manager: int
    handler: ShopHandler
    settings: ShopSettingsService
    catalog: ShopCatalog
    customers: ShopCustomers
    carts: Carts
    orders: ShopOrders
    sessions: ShopSessions
    favorites: Favorites
    sender: Sender
    ports: PortDirectory
    assortment: Assortment | None = None
    open_sales: OpenSaleService | None = None


async def seed_account(
    db: DatabaseAccess, *, kind: AccountKind = AccountKind.STORE, name: str = "ТехноМир"
) -> tuple[uuid.UUID, int]:
    """One active account with its head, for the showcase to belong to."""
    user, account = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, account)) as session:
        session.add(
            Organization(
                id=account,
                slug=f"store-{account.hex[:8]}",
                name=name,
                kind=kind.value,
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=account,
                user_id=user,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
    return account, MANAGER_CHAT


async def showcase(  # noqa: PLR0913 — the test names every switch of the showcase
    db: DatabaseAccess,
    *,
    kind: AccountKind = AccountKind.STORE,
    products: tuple[StorefrontProduct, ...] = (PRODUCT,),
    categories: tuple[str | StorefrontCategory, ...] = ("phones",),
    catalog: SupplierCatalog | None = None,
    supplier_products: tuple[OpenProduct, ...] = (),
    with_sales: bool = False,
    description: str = "",
    assistant: ShopAssistant | None = None,
) -> Showcase:
    """Build the storefront handler over doubles and an enabled settings row."""
    account, manager = await seed_account(db, kind=kind)
    ports = PortDirectory()
    bindings: list[Any] = [PUBLIC_ACCOUNT_READER.bind(AccountDirectory())]
    assortment = None
    open_sales = None
    if kind is AccountKind.STORE:
        assortment = Assortment(products, categories)
        bindings.extend((STORE_ASSORTMENT.bind(assortment), STORE_PRICES.bind(assortment)))
        if with_sales:
            open_sales = OpenSaleService(db.transactions, EventOutbox(EventTypes(SALES_EVENTS)))
            bindings.append(OPEN_SALES.bind(open_sales))
    else:
        catalog_port = cast(
            "OpenCatalog",
            catalog
            or SupplierCatalog(
                account,
                supplier_products,
                categories=tuple(item for item in categories if isinstance(item, str)),
            ),
        )
        bindings.append(OPEN_CATALOG.bind(catalog_port))
    ports.install(bindings)
    settings = ShopSettingsService(db.transactions)
    await settings.write(
        account,
        SettingsPatch(
            enabled=True,
            manager_username="manager",
            title="Витрина",
            description=description,
        ),
    )
    customers = ShopCustomers(db.transactions)
    carts = Carts(db.transactions)
    orders = ShopOrders(db.transactions, ports=ports)
    sessions = ShopSessions(db.transactions)
    favorites = Favorites(db.transactions)
    catalog_service = ShopCatalog(ports)
    handler = ShopHandler(
        ShopParts(
            db.transactions,
            ports,
            settings,
            catalog_service,
            customers,
            carts,
            orders,
            sessions,
            favorites,
            assistant,
        )
    )
    return Showcase(
        account,
        manager,
        handler,
        settings,
        catalog_service,
        customers,
        carts,
        orders,
        sessions,
        favorites,
        Sender(),
        ports,
        assortment,
        open_sales,
    )


async def submit(sc: Showcase, step: Step) -> None:
    """Feed one message or button press to the handler."""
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
        bot_username=step.bot_username,
        document=step.document,
    )
    handled = await sc.handler.handle(sc.account, update, sc.sender)
    assert handled is True


def labels(keyboard: BotKeyboard) -> list[str]:
    """Every button label of a keyboard in row order."""
    return [button.text for row in keyboard for button in row]


async def onboard(sc: Showcase, user: BotUser, start_id: int = 1) -> int:
    """Complete the first-run profile when the buyer's phone and address are missing."""
    await submit(sc, Step(user.id, user, start_id, text="/start"))
    await submit(sc, Step(user.id, user, start_id + 1, phone="+79991234567"))
    await submit(sc, Step(user.id, user, start_id + 2, text="Москва, Ленина 1"))
    return start_id + 3
