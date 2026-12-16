"""The bot's `/price`, `/stock`, `/orders` and `/sale` commands (G5.6)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.open import OPEN_ORDERS, OpenOrderFilter
from gorbusha.features.sales.contracts import SaleChannel, SaleDraft, SaleLine, SaleStatus
from gorbusha.features.sales.contracts.open import OPEN_SALES
from gorbusha.features.shop_bot.contracts.bot import BotCommand
from gorbusha.features.workspaces.contracts import AccountKind

HELP_SUPPLIER = (
    "Команды поставщика:\n"
    "/price SKU 1000 — закупочная цена\n"
    "/stock SKU 12 — остаток\n"
    "/orders — последние заказы"
)
HELP_STORE = "Команды магазина:\n/orders — последние заказы\n/sale SKU 1 1500 — продажа"
SUPPLIER_COMMANDS = (
    BotCommand("start", "Список команд"),
    BotCommand("price", "Изменить закупочную цену"),
    BotCommand("stock", "Изменить остаток"),
    BotCommand("orders", "Последние заказы"),
)
STORE_COMMANDS = (
    BotCommand("start", "Список команд"),
    BotCommand("orders", "Последние заказы"),
    BotCommand("sale", "Записать продажу"),
)


def staff_commands(kind: AccountKind) -> tuple[BotCommand, ...]:
    """The native menu commands of the staff bot for this account kind."""
    return SUPPLIER_COMMANDS if kind is AccountKind.SUPPLIER else STORE_COMMANDS


@dataclass(frozen=True, slots=True)
class CommandRequest:
    org_id: UUID
    user_id: UUID
    text: str
    update_id: int
    bot_username: str
    kind: AccountKind


class TelegramCommands:
    """Runs one command in the connection's account and returns its reply."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def execute(self, request: CommandRequest) -> str:
        parts = request.text.strip().split()
        if not parts:
            return _help(request.kind)
        try:
            return await self._dispatch(request, parts[0].lower(), parts[1:])
        except AppError as refused:
            return f"Не удалось: {refused.code}"
        except ValueError, InvalidOperation:
            return _help(request.kind)

    async def _dispatch(self, request: CommandRequest, command: str, args: list[str]) -> str:
        if command in {"/price", "/stock"} and request.kind is not AccountKind.SUPPLIER:
            return "Команда доступна только поставщику"
        if command == "/sale" and request.kind is not AccountKind.STORE:
            return "Команда доступна только магазину"
        handler = {
            "/price": self._price,
            "/stock": self._stock,
            "/orders": self._orders,
            "/sale": self._sale,
        }.get(command)
        if handler is None:
            return _help(request.kind)
        return await handler(request, args)

    async def _price(self, request: CommandRequest, args: list[str]) -> str:
        sku, value = _two(args)
        price_item = await self._ports.get(OPEN_CATALOG).set_price(
            request.org_id, sku, _decimal(value)
        )
        return f"{price_item.sku}: цена {_money(price_item.price)}"

    async def _stock(self, request: CommandRequest, args: list[str]) -> str:
        sku, value = _two(args)
        stock = await self._ports.get(OPEN_CATALOG).set_stock(request.org_id, sku, int(value))
        return f"{stock.sku}: остаток {stock.stock}"

    async def _orders(self, request: CommandRequest, args: list[str]) -> str:
        del args
        page = await self._ports.get(OPEN_ORDERS).list(
            request.org_id,
            request.kind.value,
            OpenOrderFilter(limit=5),
        )
        if not page.items:
            return "Заказов нет"
        return "\n".join(
            f"{item.number} · {item.status} · {_money(item.total)}" for item in page.items
        )

    async def _sale(self, request: CommandRequest, args: list[str]) -> str:
        sku, quantity, price_text = _three(args)
        sale = await self._ports.get(OPEN_SALES).record(
            request.org_id,
            SaleDraft(
                external_id=f"telegram:{request.update_id}",
                channel=SaleChannel.TELEGRAM,
                status=SaleStatus.PAID,
                customer="Telegram",
                lines=(
                    SaleLine(
                        sku,
                        sku,
                        int(quantity),
                        _decimal(price_text),
                        Decimal("0"),
                    ),
                ),
                bot_username=request.bot_username,
                occurred_at=datetime.now(UTC),
            ),
            f"telegram:{request.update_id}",
        )
        return f"{sale.number}: продажа {_money(sale.total)}"


def _help(kind: AccountKind) -> str:
    return HELP_SUPPLIER if kind is AccountKind.SUPPLIER else HELP_STORE


def _two(args: list[str]) -> tuple[str, str]:
    if len(args) != 2:
        raise ValueError
    return args[0], args[1]


def _three(args: list[str]) -> tuple[str, str, str]:
    if len(args) != 3:
        raise ValueError
    return args[0], args[1], args[2]


def _decimal(value: str) -> Decimal:
    number = Decimal(value.replace(",", "."))
    if number < 0:
        raise ValueError
    return number


def _money(value: Decimal) -> str:
    return f"{value.normalize():,.2f}".replace(",", " ")
