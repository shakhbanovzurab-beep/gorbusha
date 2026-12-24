"""Reading a 1C export in CommerceML 2, the format 1C gives to sites and marketplaces.

1C writes a classifier with the tree of groups, a catalogue of goods that name their groups by
id, and a package of offers with prices and stock. They come as one XML file or as a ZIP of
several (`import.xml` and `offers.xml`). Everything is matched by the ids 1C gives, so a
renamed group or a moved product stays the same one.
"""

import io
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Final

# Отсюда только имена типов: сам XML разбирает defusedxml.
from xml.etree.ElementTree import Element, ParseError  # nosec B405

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import ValidationError

from gorbusha.core.documents.readers import UnreadableError, checked_zip
from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import PriceType, SheetKind
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
    SheetResult,
)
from gorbusha.features.catalog.domain.price_intake.ports import WorkbookReadError
from gorbusha.features.catalog.domain.price_intake.price_meaning import stated_meanings
from gorbusha.features.catalog.domain.supplier_groups import MAX_DEPTH

ROOT: Final = "КоммерческаяИнформация"
SHEET: Final = "1C"
CURRENCIES: Final = {"RUR": "RUB", "РУБ": "RUB", "643": "RUB", "840": "USD", "978": "EUR"}
ZIP: Final = b"PK\x03\x04"
# Дерево XML занимает в памяти воркера на порядок больше файла.
MAX_XML: Final = 32 * 1024 * 1024
type Price = tuple[Decimal, PriceType, str]


@dataclass(slots=True)
class _Good:
    """One product or one of its variants, gathered from both parts of the export."""

    name: str = ""
    sku: str = ""
    brand: str = ""
    group: str = ""
    prices: list[Price] = field(default_factory=list)
    stock: int | None = None


@dataclass(slots=True)
class _Export:
    """Everything the documents of one export say, by the ids of 1C."""

    groups: dict[str, tuple[str, ...]] = field(default_factory=dict)
    goods: dict[str, _Good] = field(default_factory=dict)
    offers: dict[str, _Good] = field(default_factory=dict)
    price_types: dict[str, tuple[PriceType, str]] = field(default_factory=dict)


class CommerceMlReader:
    """Turns a 1C export into the canonical rows of a price list."""

    def read(self, data: bytes) -> SheetResult | None:
        """The export's offers; None when the file is not a 1C export."""
        documents = _documents(data)
        if not documents:
            return None
        export = _Export()
        for document in documents:
            _read_groups(document, export)
        for document in documents:
            _read_goods(document, export)
            _read_price_types(document, export)
        for document in documents:
            _read_offers(document, export)
        return _sheet(export)


def _documents(data: bytes) -> list[Element]:
    """The CommerceML roots of the file; an unsafe or a broken one is refused."""
    if data.startswith(ZIP):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [name for name in archive.namelist() if name.lower().endswith(".xml")]
            # Таблица или документ — тоже ZIP с XML: их читает другой читатель.
            if not names or "[Content_Types].xml" in names or "content.xml" in names:
                return []
            try:
                checked_zip(data)
            except UnreadableError as error:
                raise WorkbookReadError("too_large") from error
            parts = [archive.read(name) for name in sorted(names)]
    elif data.lstrip(b"\xef\xbb\xbf\xff\xfe \r\n\t")[:1] == b"<":
        parts = [data]
    else:
        return []
    if sum(map(len, parts)) > MAX_XML and any(map(_named, parts)):
        raise WorkbookReadError("too_large")
    return [root for part in parts if (root := _root(part)) is not None]


def _named(data: bytes) -> bool:
    """Whether the document names the CommerceML root in one of the encodings 1C writes."""
    return any(ROOT.encode(encoding) in data for encoding in ("utf-8", "cp1251", "utf-16-le"))


def _root(data: bytes) -> Element | None:
    if not _named(data):
        return None
    try:
        root = fromstring(data)
    except (ParseError, DefusedXmlException, ValueError) as error:
        raise WorkbookReadError("unreadable_file") from error
    return root if _tag(root) == ROOT else None


def _tag(node: Element) -> str:
    """The element's name without the namespace some versions of 1C add."""
    return node.tag.rpartition("}")[2]


def _child(node: Element | None, *path: str) -> Element | None:
    for name in path:
        node = None if node is None else next((item for item in node if _tag(item) == name), None)
    return node


def _children(node: Element | None, *path: str) -> Iterator[Element]:
    parent = _child(node, *path[:-1])
    if parent is not None:
        yield from (item for item in parent if _tag(item) == path[-1])


def _text(node: Element | None, *path: str) -> str:
    found = _child(node, *path)
    return "" if found is None else " ".join((found.text or "").split())


def _read_groups(root: Element, export: _Export) -> None:
    pending: list[tuple[Element, tuple[str, ...]]] = [
        (item, ()) for item in _children(root, "Классификатор", "Группы", "Группа")
    ]
    while pending:
        node, above = pending.pop()
        path = (*above, _text(node, "Наименование"))
        if len(path) > MAX_DEPTH:
            continue
        export.groups[_text(node, "Ид")] = path
        pending.extend((item, path) for item in _children(node, "Группы", "Группа"))


def _read_goods(root: Element, export: _Export) -> None:
    for node in _children(root, "Каталог", "Товары", "Товар"):
        export.goods[_text(node, "Ид")] = _Good(
            name=_text(node, "Наименование"),
            sku=_text(node, "Артикул"),
            brand=_text(node, "Изготовитель", "Наименование"),
            group=_text(node, "Группы", "Ид"),
        )


def _packages(root: Element) -> Iterable[Element]:
    return (
        item for item in root if _tag(item) in {"ПакетПредложений", "ИзмененияПакетаПредложений"}
    )


def _read_price_types(root: Element, export: _Export) -> None:
    for package in (*_packages(root), *_children(root, "Классификатор")):
        for node in _children(package, "ТипыЦен", "ТипЦены"):
            meanings = stated_meanings([_text(node, "Наименование")])
            meaning = next(iter(meanings)) if len(meanings) == 1 else PriceType.BASE
            export.price_types[_text(node, "Ид")] = (meaning, _currency(_text(node, "Валюта")))


def _read_offers(root: Element, export: _Export) -> None:
    for package in _packages(root):
        for node in _children(package, "Предложения", "Предложение"):
            key = _text(node, "Ид")
            # «товар#характеристика»: вариант берёт группу и бренд у своего товара.
            good = export.goods.get(key.partition("#")[0], _Good())
            offer = export.offers.setdefault(key, _Good())
            offer.name = _text(node, "Наименование") or offer.name or good.name
            offer.sku = _text(node, "Артикул") or offer.sku or good.sku
            offer.brand, offer.group = good.brand, good.group
            offer.prices.extend(_prices(node, export))
            stock = _stock(node)
            offer.stock = offer.stock if stock is None else stock


def _prices(node: Element, export: _Export) -> Iterator[Price]:
    for price in _children(node, "Цены", "Цена"):
        amount = _number(_text(price, "ЦенаЗаЕдиницу"))
        if amount is None or amount <= 0:
            continue
        meaning, currency = export.price_types.get(
            _text(price, "ИдТипаЦены"), (PriceType.BASE, "RUB")
        )
        stated = _text(price, "Валюта")
        yield amount, meaning, _currency(stated) if stated else currency


def _number(text: str) -> Decimal | None:
    """A number as 1C writes it: `12.990` is under thirteen here, never thousands."""
    try:
        value = Decimal(text.replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _currency(code: str) -> str:
    text = code.upper().rstrip(".")
    return CURRENCIES.get(text, text if len(text) == 3 and text.isascii() else "RUB")


def _stock(node: Element) -> int | None:
    """The quantity of the offer: its own field, or the sum over the warehouses."""
    stated = _text(node, "Количество")
    warehouses = [item.get("КоличествоНаСкладе") for item in _children(node, "Склад")]
    rests = [_text(item, "Количество") for item in _rests(node)]
    found = [_number(text) for text in ([stated] if stated else [*warehouses, *rests]) if text]
    amounts = [amount for amount in found if amount is not None]
    # Пусто — остаток не выгружен; ноль — товара нет.
    return max(0, int(sum(amounts))) if amounts else None


def _rests(node: Element) -> Iterator[Element]:
    for rest in _children(node, "Остатки", "Остаток"):
        places = list(_children(rest, "Склад"))
        yield from places or [rest]


def _sheet(export: _Export) -> SheetResult:
    rows: list[CanonicalRow] = []
    quarantine: list[QuarantineEntry] = []
    source = export.offers or export.goods
    for number, good in enumerate(source.values(), start=1):
        made = _rows(number, good, export.groups)
        rows.extend(made)
        if not made:
            code = "name_missing" if not good.name else "price_missing"
            quarantine.append(
                QuarantineEntry(
                    sheet=SHEET, row=number, code=code, raw_payload={"line": good.name[:1000]}
                )
            )
    return SheetResult(
        sheet=SHEET, kind=SheetKind.TABLE, rows=tuple(rows), quarantine=tuple(quarantine)
    )


def _rows(number: int, good: _Good, groups: dict[str, tuple[str, ...]]) -> Sequence[CanonicalRow]:
    if not good.name:
        return ()
    path = groups.get(good.group, ())
    payload: dict[str, object] = {"source_sheet": SHEET, "source_row": number}
    if path:
        payload |= {"group_id": good.group, "group_path": list(path)}
    prices: list[tuple[Decimal | None, PriceType, str]] = list(good.prices)
    if not prices and good.stock is not None:
        prices = [(None, PriceType.BASE, "RUB")]
    try:
        return [
            make_row(
                RowSpec(
                    raw_name=good.name,
                    price=price,
                    price_type=meaning,
                    brand=good.brand or None,
                    sku=good.sku or None,
                    currency=currency,
                    stock_qty=good.stock,
                    category=path[-1] if path else None,
                    raw_payload=payload,
                )
            )
            for price, meaning, currency in prices
        ]
    except ValueError, ValidationError:
        return ()
