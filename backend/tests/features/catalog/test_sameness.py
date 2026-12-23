"""The same product from two suppliers: every characteristic agrees (ADR 0097)."""

import pytest

from gorbusha.features.catalog.domain.sameness import color_of, sameness_key


@pytest.mark.parametrize(
    ("left", "right"),
    [
        (
            ("Apple", "Apple iPhone 16 128GB Черный (EAC)"),
            ("Apple", "iPhone 16 128Gb Black"),
        ),
        (
            ("Samsung", "Galaxy S25 Ultra 12/256 Титановый серый"),
            ("Samsung", "Samsung Galaxy S25 Ultra 12/256GB Titanium Gray"),
        ),
        (
            ("Apple", "MacBook Air 13 M4 16/512 Midnight"),
            ("Apple", "Apple MacBook Air 13 M4 16GB/512GB Midnight"),
        ),
    ],
)
def test_differently_written_names_of_one_product_share_the_key(
    left: tuple[str, str], right: tuple[str, str]
) -> None:
    assert sameness_key(*left, None, None) == sameness_key(*right, None, None)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("iPhone 16 128GB Black", "iPhone 16 128GB White"),
        ("iPhone 16 128GB Black", "iPhone 16 256GB Black"),
        ("iPhone 16 128GB Black", "iPhone 16 Pro 128GB Black"),
        ("iPhone 17 Pro 256GB Deep Blue", "iPhone 17 Pro 256GB Blue"),
        ("MacBook Pro 14 M5 24/1024 Silver", "MacBook Pro 14 M5 Pro 24/1024 Silver"),
        ("Пылесос вертикальный", "Фен для волос"),
    ],
)
def test_a_different_characteristic_is_a_different_product(left: str, right: str) -> None:
    assert sameness_key("Apple", left, None, None) != sameness_key("Apple", right, None, None)


def test_the_suppliers_colour_column_counts_like_a_colour_in_the_name() -> None:
    assert color_of("iPhone 16 128GB", "Черный") == "black"
    assert sameness_key("Apple", "iPhone 16 128GB", None, "Black") == sameness_key(
        "Apple", "iPhone 16 128GB Черный", None, None
    )
