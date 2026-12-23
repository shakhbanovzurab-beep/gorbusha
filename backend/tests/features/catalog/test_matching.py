"""One product written differently across vendors' price lists (G1.2, ADR 0097).

The pairs that must not match come from real price lists: the matcher used to join them, and
the second row of each pair vanished from the catalogue with its own price.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gorbusha.features.catalog.domain.matching import (
    compare,
    edit_distance,
    identity,
    same_product,
)


def matched(left: str, right: str, brand: str | None = None) -> bool:
    return same_product(identity(left, brand), identity(right, brand)) is not None


@pytest.mark.parametrize(
    ("left", "right", "brand"),
    [
        ("iPhone 15 128Gb Black", "15 128GB Black", "Apple"),
        ("iPhone 15 128Gb Black", "iPhone 15 128Gb Blak", "Apple"),
        ("Poco F8 Pro 12+ 256Gb Black", "Poco F8 Pro 12/256GB Black", "Xiaomi"),
        ("A65 F/DS 4+ 64Gb Black", "A65 F DS 4/64GB Black", "Samsung"),
        (
            "Omnibook 3 BU0305DX 16 Core Ultra 5-225U 8+ 512Gb Silver",
            "Omnibook 3 BU0305DX 16 Core Ultra 5 225U 8/512GB Silver",
            "HP",
        ),
        (
            "Samsung Galaxy S24 Ultra 12+256Gb Titanium Black",
            "Galaxy S24 Ultra 12/256GB Titanium Black",
            "Samsung",
        ),
        ("Mac Mini Silver (M6, 16GB, 256GB)", "Mac Mini Silver (M6 16GB 256GB)", "Apple"),
        ("Samsung Galaxy A55 8/128GB Черный (EAC)", "Galaxy A55 8+128Gb Black", "Samsung"),
        ("Пылесос V15 беспроводной синий", "Dyson пылесос беспроводный V15 Blue", "Dyson"),
        ("Чайник электрический белый", "Чайник электрический белая", "Xiaomi"),
        ("iPad 11 128Gb Blue", "iPad 11 128Gb Blue Wi-Fi", "Apple"),
    ],
)
def test_one_product_written_differently_matches(left: str, right: str, brand: str) -> None:
    assert matched(left, right, brand)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("iPhone 15 128Gb Black", "iPhone 15 256Gb Black"),
        ("iPhone 15 128Gb Black", "iPhone 16 128Gb Black"),
        ("iPhone 15 Pro", "iPhone 15 Pro Max"),
        ("Poco F8 Pro 12+ 256Gb Black", "Poco F8 Pro 8+256Gb Black"),
        ("AirPods 4", "AirPods 4 ANC"),
        ("AirPods 4 White", "AirPods 4 Black"),
        ("Apple Watch SE 3 40 Midnight", "Apple Watch SE 3 44 Midnight"),
        ("Google Pixel 9 5G", "Google Pixel 9 4G"),
        ("iPhone 15 128Gb Black", "Samsung Galaxy A55 128Gb Black"),
        ("iPhone 17 256Gb White", "iPhone 17e 256Gb White"),
        ("iPhone 16e 256Gb White", "iPhone 17e 256Gb White"),
        ("MacBook Pro 14 M5 24+ 1Tb Silver", "MacBook Pro 14 M5 Pro 24+ 1Tb Silver"),
        ("MacBook Air 13 M5 10/8 Core 16+ 512Gb", "MacBook Air 13 M5 10/10 Core 16+ 512Gb"),
        ("iPad mini 8.3 256Gb Midnight Wi-Fi", "iPad mini 8.3 256Gb Midnight Wi-Fi Nano-texture"),
        ("iPad 11 128Gb Blue", "iPad 11 128Gb Blue LTE"),
        ("AirPods 5", "AirPods 5 with Wireless Charging Case White"),
        ("Galaxy A08 SM-A085F 4/128GB Зеленый (EAC)", "Galaxy A08 SM-A085F 4/128GB Синий (EAC)"),
        ("Galaxy A57 8/128Gb Голубой", "Galaxy A57 8/128Gb Синий"),
        ("Redmi Note 14 256GB Red", "Redmi Note 14 256GB Black"),
        ("Xiaomi 14 256GB Black", "Xiaomi Redmi 14 256GB Black"),
        ("Стиральная машина белая", "Сушильная машина белая"),
        ("Чехол силиконовый черный", "Чехол силиконовый красный"),
        ("Наушники накладные", "Наушники вкладыши"),
        ("吸尘器 无线", "洗衣机 白色"),
    ],
)
def test_a_different_variant_does_not_match(left: str, right: str) -> None:
    assert not matched(left, right)


def test_leo_s_candidates_stay_wider_than_what_an_import_joins() -> None:
    line, product = identity("AirPods 5", "Apple"), identity("AirPods 5 USB-C White", "Apple")

    assert compare(line, product) is not None
    assert same_product(line, product) is None


def table_distance(left: str, right: str) -> int:
    """Levenshtein's distance by its definition, to check the fast one against."""
    previous = list(range(len(right) + 1))
    for index, char in enumerate(left, 1):
        current = [index]
        for column, other in enumerate(right, 1):
            current.append(
                min(current[-1] + 1, previous[column] + 1, previous[column - 1] + (char != other))
            )
        previous = current
    return previous[-1]


@given(st.text("abcя", max_size=70), st.text("abcя", max_size=70))
def test_the_fast_edit_distance_equals_the_definition(left: str, right: str) -> None:
    assert edit_distance(left, right) == table_distance(left, right)
