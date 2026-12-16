"""The store's assortment read model and its SKU rules (G11.1)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from gorbusha.features.inventory.domain.products import (
    MANUAL,
    PURCHASE,
    ManualDraft,
    ProductPatch,
    Purchase,
    Setting,
    SkuTakenError,
    Sold,
    build_assortment,
    check_manual_sku,
    normalize_sku,
)

NOW = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
PRODUCT = uuid4()


def setting(  # noqa: PLR0913 — the test names every column it varies
    *,
    product_id: UUID | None = None,
    sku: str | None = "STORE-1",
    name: str | None = "Manual phone",
    supplier_name: str | None = "Склад",
    purchase_price: Decimal | None = Decimal("700"),
    retail_price: Decimal | None = Decimal("1000"),
    stock_adjustment: int = 4,
    manual: bool = True,
    hidden_at: datetime | None = None,
) -> Setting:
    return Setting(
        id=uuid4(),
        product_id=product_id,
        sku=sku,
        name=name,
        supplier_name=supplier_name,
        purchase_price=purchase_price,
        retail_price=retail_price,
        stock_adjustment=stock_adjustment,
        manual=manual,
        updated_at=NOW,
        hidden_at=hidden_at,
    )


def test_a_bought_product_keeps_the_latest_price_and_subtracts_paid_sales() -> None:
    purchases = (
        Purchase(PRODUCT, "A-1", "Phone", "Поставщик", 3, Decimal("1000"), NOW),
        Purchase(PRODUCT, "A-1", "Phone", "Поставщик", 2, Decimal("1100"), NOW),
    )
    sold = (Sold("a-1", 1),)
    bought = setting(
        product_id=PRODUCT,
        sku=None,
        name=None,
        supplier_name=None,
        purchase_price=None,
        retail_price=Decimal("1500"),
        stock_adjustment=-1,
        manual=False,
    )

    items = build_assortment(purchases, sold, (bought,))

    assert len(items) == 1
    item = items[0]
    assert item.source == PURCHASE
    assert item.purchased == 5
    assert item.sold == 1
    assert item.stock == 3
    assert item.purchase_price == Decimal("1100")
    assert item.retail_price == Decimal("1500")
    assert item.supplier_name == "Поставщик"


def test_a_hidden_bought_product_stays_hidden_until_a_newer_delivery() -> None:
    purchases = (Purchase(PRODUCT, "A-1", "Phone", "Поставщик", 2, Decimal("1000"), NOW),)
    hidden = setting(
        product_id=PRODUCT,
        sku=None,
        name=None,
        supplier_name=None,
        purchase_price=None,
        retail_price=Decimal("1500"),
        stock_adjustment=0,
        manual=False,
        hidden_at=NOW,
    )

    assert build_assortment(purchases, (), (hidden,)) == ()
    later = Purchase(
        PRODUCT, "A-1", "Phone", "Поставщик", 3, Decimal("1100"), NOW + timedelta(seconds=1)
    )
    assert len(build_assortment((*purchases, later), (), (hidden,))) == 1


def test_a_manual_item_starts_from_its_own_stock_and_subtracts_paid_sales() -> None:
    items = build_assortment((), (Sold("store-1", 2),), (setting(),))

    assert len(items) == 1
    item = items[0]
    assert item.source == MANUAL
    assert item.purchased == 0
    assert item.sold == 2
    assert item.stock == 2


def test_a_sku_is_matched_without_case_or_spaces() -> None:
    assert normalize_sku(" A-1 ") == "a-1"


def test_a_manual_sku_may_not_repeat_a_bought_or_manual_one() -> None:
    with pytest.raises(SkuTakenError):
        check_manual_sku("A-1", (), {"a-1"})
    with pytest.raises(SkuTakenError):
        check_manual_sku("store-1", (setting(),), set())
    check_manual_sku("NEW-1", (setting(),), {"a-1"})


def test_a_manual_draft_and_a_patch_are_explicit_inputs() -> None:
    draft = ManualDraft("NEW-1", "New phone", stock=2)
    patch = ProductPatch(provided=frozenset({"retail_price"}), retail_price=Decimal("900"))

    assert draft.stock == 2
    assert patch.provided == frozenset({"retail_price"})
