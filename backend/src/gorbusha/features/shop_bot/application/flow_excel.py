"""Excel catalogue export and order import in the Telegram showcase."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from html import escape

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.excel_import import (
    MAX_EXCEL_BYTES,
    ExcelFileError,
    ImportRow,
    parse_workbook,
)
from gorbusha.features.shop_bot.application.excel_plan import plan_import, short_text
from gorbusha.features.shop_bot.application.reply import reply, send
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotDocument, BotTarget
from gorbusha.features.shop_bot.domain.products import ShopProduct
from gorbusha.features.shop_bot.domain.shop import money

EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FILENAME = "gorbusha-catalog.xlsx"
DOWNLOAD_CAPTION = (
    "Файл со всеми товарами по брендам. Отметьте нужные товары (✓ или ✕), "
    "укажите количество и отправьте файл обратно боту."
)
UPLOAD_HINT = (
    "Скачайте файл кнопкой «Скачать прайс», отметьте нужные товары (✓ или ✕), "
    "укажите количество и отправьте файл обратно боту."
)
MENU_BUTTONS = ((BotButton("Корзина", data="cart"),), (BotButton("В меню", data="menu"),))
ADDED_LIMIT = 20
ERROR_LIMIT = 30
REPORT_LIMIT = 3500


@dataclass(slots=True)
class _ApplyState:
    existing: dict[str, int]
    warnings: list[str]
    errors: list[str]
    added: list[tuple[ShopProduct, int]] = field(default_factory=list)


class ExcelFlow:
    """Downloads the whole catalogue and applies a filled workbook to the basket."""

    def __init__(self, catalog: ShopCatalog, carts: Carts) -> None:
        self._catalog = catalog
        self._carts = carts

    async def download(self, turn: Turn, data: str) -> None:
        del data
        products = await self._catalog.all_products(turn.account_id, turn.kind)
        content = await asyncio.to_thread(_workbook, products)
        sent = await turn.sender.send_document(
            BotTarget(turn.account_id, turn.update.chat_id), FILENAME, content, DOWNLOAD_CAPTION
        )
        if not sent:
            await send(turn, "Не удалось отправить файл Excel. Попробуйте ещё раз.")

    async def upload(self, turn: Turn, data: str) -> None:
        del data
        await reply(turn, UPLOAD_HINT, ((BotButton("Скачать прайс", data="download"),),))

    async def receive(self, turn: Turn, document: BotDocument) -> None:
        if not _is_xlsx(document):
            await send(
                turn,
                "Отправьте файл Excel в формате .xlsx, скачанный кнопкой «Скачать прайс».",
            )
            return
        if document.file_size is not None and document.file_size > MAX_EXCEL_BYTES:
            await send(turn, "Файл больше 10 МБ — уменьшите его и отправьте снова.")
            return
        content = await turn.sender.download_document(turn.account_id, document.file_id)
        if content is None:
            await send(turn, "Не удалось скачать файл из Telegram. Попробуйте ещё раз.")
            return
        try:
            rows = await asyncio.to_thread(parse_workbook, content)
        except ExcelFileError as error:
            await send(turn, f"Не удалось прочитать файл: {escape(str(error))}")
            return
        if not rows:
            await send(
                turn,
                "В файле не отмечено ни одного товара. Поставьте ✓ или ✕ в колонке «Выбрать».",
            )
            return
        await self._apply(turn, rows)

    async def _apply(self, turn: Turn, rows: tuple[ImportRow, ...]) -> None:
        products = await self._catalog.all_products(turn.account_id, turn.kind)
        existing = {
            line.ref: line.quantity
            for line in await self._carts.lines(turn.account_id, turn.customer.id)
        }
        plan = await asyncio.to_thread(plan_import, rows, products, existing)
        state = _ApplyState(existing, list(plan.warnings), list(plan.errors))
        await self._add(turn, plan.chosen, state)
        lines = _report(state.added, state.warnings, state.errors)
        await _send_report(turn, lines)

    async def _add(
        self,
        turn: Turn,
        chosen: tuple[tuple[ShopProduct, int], ...],
        state: _ApplyState,
    ) -> None:
        for product, requested in chosen:
            before = state.existing.get(product.ref, 0)
            try:
                change = await self._carts.add(
                    turn.account_id, turn.customer.id, product, requested
                )
            except AppError:
                state.errors.append(
                    f"«{escape(short_text(product.name))}»: не удалось добавить в корзину."
                )
                continue
            actual = max(0, change.quantity - before)
            state.existing[product.ref] = change.quantity
            if change.limited:
                state.warnings.append(
                    f"«{escape(short_text(product.name))}»: остаток изменился, в корзине теперь "
                    f"{change.quantity} шт."
                )
            if actual > 0:
                state.added.append((product, actual))


def _report(
    added: list[tuple[ShopProduct, int]], warnings: list[str], errors: list[str]
) -> list[str]:
    lines = ["<b>Импорт заказа из Excel</b>"]
    if added:
        lines.append("")
        lines.append(
            f"✅ Добавлено в корзину: {len(added)} поз. · {sum(qty for _, qty in added)} шт."
        )
        for product, quantity in added[:ADDED_LIMIT]:
            lines.append(
                f"• {escape(short_text(product.name))} × {quantity} — "
                f"{money(product.price * quantity)} ₽"
            )
        if len(added) > ADDED_LIMIT:
            lines.append(f"• и ещё {len(added) - ADDED_LIMIT} поз.")
    if warnings:
        lines.extend(["", "<b>Обратите внимание</b>"])
        lines.extend(f"• {warning}" for warning in warnings[:ADDED_LIMIT])
    if errors:
        lines.extend(["", "<b>Не удалось добавить</b>"])
        lines.extend(f"• {error}" for error in errors[:ERROR_LIMIT])
        if len(errors) > ERROR_LIMIT:
            lines.append(f"• и ещё ошибок: {len(errors) - ERROR_LIMIT}")
    if errors:
        lines.extend(["", "Исправьте файл и отправьте его снова, если остались ошибки."])
    return lines


async def _send_report(turn: Turn, lines: list[str]) -> None:
    target = BotTarget(turn.account_id, turn.update.chat_id)
    chunks = _chunks(lines, REPORT_LIMIT)
    for index, chunk in enumerate(chunks):
        keyboard = MENU_BUTTONS if index == len(chunks) - 1 else ()
        await turn.sender.send(target, "\n".join(chunk), keyboard)


def _workbook(products: Sequence[ShopProduct]) -> bytes:
    from gorbusha.features.shop_bot.application.excel_export import (  # noqa: PLC0415 — openpyxl грузится с первым файлом
        build_export_workbook,
    )

    return build_export_workbook(products)


def _chunks(lines: list[str], limit: int) -> list[list[str]]:
    chunks: list[list[str]] = []
    current: list[str] = []
    size = 0
    for line in lines:
        if current and size + len(line) + 1 > limit:
            chunks.append(current)
            current = []
            size = 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append(current)
    return chunks


def _is_xlsx(document: BotDocument) -> bool:
    filename = (document.file_name or "").casefold()
    return filename.endswith(".xlsx") or document.mime_type == EXCEL_MIME
