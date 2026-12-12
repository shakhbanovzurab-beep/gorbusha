"""The store's rows of a read price list (2026-12-12).

The file is read by the catalogue's intake (`PRICE_LIST_READER`), the same engine as a
supplier's catalogue. A store keeps two prices: what it pays (purchase, else a bare price,
else wholesale) and what it sells for (retail).
"""

from typing import Final

from gorbusha.features.catalog.contracts.price_lists import (
    BASE,
    PREORDER,
    PURCHASE,
    RETAIL,
    WHOLESALE,
    ReadOffer,
)
from gorbusha.features.inventory.domain.imports import (
    COUNTRIES,
    ImportRow,
    RowProblem,
    generated_sku,
    memory_label,
)

PAID: Final = (PURCHASE, BASE, WHOLESALE, PREORDER)


def import_row(offer: ReadOffer) -> ImportRow | RowProblem:
    """The store's row of an offer, or why it cannot be one."""
    name = offer.name.strip()
    if not name:
        return RowProblem(offer.sheet, offer.row, "name_required")
    purchase = next((offer.prices[key] for key in PAID if key in offer.prices), None)
    retail = offer.prices.get(RETAIL)
    if purchase is None and retail is None and offer.stock is None:
        return RowProblem(offer.sheet, offer.row, "price_or_stock_required")
    sku = (offer.sku or "").strip()[:120]
    return ImportRow(
        sheet=offer.sheet,
        row=offer.row,
        name=name[:300],
        sku=sku or generated_sku(name),
        supplier=(offer.supplier or "")[:120],
        category=(offer.category or "")[:120],
        purchase_price=purchase,
        retail_price=retail,
        stock=None if offer.preorder else offer.stock,
        generated_sku=not sku,
        memory=memory_label(offer.storage_gb),
        color=(offer.color or "")[:80],
        country=COUNTRIES.get(offer.region, offer.region) if offer.region else "",
    )
