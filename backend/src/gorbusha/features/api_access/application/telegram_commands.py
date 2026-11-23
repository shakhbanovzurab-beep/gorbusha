"""The bot's `/price`, `/stock`, `/orders` and `/sale` commands (G5.6)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.open import OPEN_ORDERS, OpenOrderFilter
from gorbusha.features.sales.contracts import (
    SaleChannel,
    SaleDraft,
    SaleLine,
    SaleStatus,
)
from gorbusha.features.sales.contracts.open import OPEN_SALES

HELP = (
    "Команды:\n"
    "/price SKU 1000 — закупочная цена\n"
    "/stock SKU 12 — остаток\n"
    "/orders — последние заказы\n"
    "/sale SKU 1 1500 — продажа"
)


@dataclass(frozen=True, slots=True)
class CommandRequest:
    home: Home
    org_id: UUID
    user_id: UUID
    text: str
    update_id: int
    bot_username: str


class TelegramCommands:
    """Runs one command in the connection's account and returns its reply."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def execute(self, request: CommandRequest) -> str:
        parts = request.text.strip().split()
        if not parts:
            return HELP
        try:
            return await self._dispatch(request, parts[0].lower(), parts[1:])
        except AppError as refused:
            return f"Не удалось: {refused.code}"
        except ValueError, InvalidOperation:
            return HELP

    async def _dispatch(self, request: CommandRequest, command: str, args: list[str]) -> str:
        if command == "/price":
            sku, value = _two(args)
            price_item = await self._ports.get(OPEN_CATALOG).set_price(
                request.home, request.org_id, sku, _decimal(value)
            )
            return f"{price_item.sku}: цена {_money(price_item.price)}"
        if command == "/stock":
            sku, value = _two(args)
            stock = await self._ports.get(OPEN_CATALOG).set_stock(
                request.home, request.org_id, sku, int(value)
            )
            return f"{stock.sku}: остаток {stock.stock}"
        if command == "/orders":
            page = await self._ports.get(OPEN_ORDERS).list(
                request.home,
                request.org_id,
                "store",
                OpenOrderFilter(limit=5),
            )
            if not page.items:
                return "Заказов нет"
            return "\n".join(
                f"{item.number} · {item.status} · {_money(item.total)}" for item in page.items
            )
        if command == "/sale":
            sku, quantity, price_text = _three(args)
            sale = await self._ports.get(OPEN_SALES).record(
                request.home,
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
        return HELP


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
