"""Closed vocabularies of the price-intake schema."""

from enum import StrEnum


class SheetKind(StrEnum):
    """How a whole sheet is parsed."""

    TABLE = "table"
    BLOCKS = "blocks"
    TEXT = "text"


class PriceType(StrEnum):
    """What a quoted amount means."""

    RETAIL = "retail"
    WHOLESALE = "wholesale"
    PURCHASE = "purchase"
    PREORDER = "preorder"
    # A bare «Цена» or «Price»: the reader of the list decides what it means for them.
    BASE = "base"


class Availability(StrEnum):
    """Whether the supplier can ship the offer now or takes a pre-order."""

    IN_STOCK = "in_stock"
    PREORDER = "preorder"


class StockHint(StrEnum):
    """What a stock cell says when it does not carry a plain quantity."""

    UNKNOWN = "unknown"
    IN_STOCK = "in_stock"
    PREORDER = "preorder"
    OUT_OF_STOCK = "out_of_stock"
