"""Fuzzy product identity across vendors' price lists (G1.2)."""

import pytest

from gorbusha.features.catalog.domain.matching import compare, identity


def matched(left: str, right: str, brand: str | None = None) -> bool:
    return compare(identity(left, brand), identity(right, brand)) is not None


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
    ],
)
def test_a_different_variant_does_not_match(left: str, right: str) -> None:
    assert not matched(left, right)
