"""What a product's name and a category's name say in the platform's languages (ADR 0128)."""

import pytest

from gorbusha.features.catalog.domain.supplier_groups import MAX_NAME, group_of_column
from gorbusha.features.catalog.domain.traits import category_traits, product_traits


@pytest.mark.parametrize(
    ("name", "brand", "kind"),
    [
        ("iPhone 18 Pro 256GB Black", "Apple", "phone"),
        ("iPhone 18 Pro Silicone Case Black", "Apple", "case"),
        ("Watch Ultra 3 49mm Titanium Case Ocean Band", "Apple", "watch"),
        ("AirPods Pro 3 with MagSafe Charging Case", "Apple", "headphones"),
        ("MacBook Pro 14 M5 Pro 24/512GB", "Apple", "laptop"),
        ("Samsung Charger 45W", "Samsung", "charger"),
        ("Honor Pad 9", "Honor", "tablet"),
        ("Galaxy Tab S11 128GB", "Samsung", "tablet"),
        ("Redmi Note 15 8/256GB", "Xiaomi", "phone"),
        ("Dyson V15 Detect", "Dyson", "vacuum"),
        ("Чехол для iPhone 16", "Apple", "case"),
        ("Apple Mac 24 10/10-Core M6 16+ 256Gb Pink", "Apple", "desktop"),
        ("Apple Mac Mini M5 Pro 15/16 Core 24+ 512Gb", "Apple", "desktop"),
        ("Apple Series SE 3 40mm S/M Star Starlight", "Apple", "watch"),
        ("Apple Watch Ultra 4 49 TC Alpine Loop M Burgundy", "Apple", "watch"),
        ("Lenovo Tab One + clear case 4+ 128Gb Luna Grey", "Lenovo", "tablet"),
        ("HP 250 G10 15.6 Intel Core 5-120U 16+ 512Gb Silver", "HP", "laptop"),
        ("Meta Aviator (Gen 3) B15 Havana 150 - 54 Size", "Meta", "glasses"),
        ("Вентилятор 120x120 Arctic Cooling P12 Pro PST", "Arctic", "component"),
        ("Сетевой фильтр Xiaomi 20W Power Strip (2C1A)", "Xiaomi", "power_strip"),
        ("A36 B/DS 8+ 128Gb Lime 5G", "Samsung", "phone"),
        ("S25 Ultra Silicone Case", "Samsung", "case"),
        ("Сумка для ноутбука Sumdex NRN-411CM", "Sumdex", "accessories"),
    ],
)
def test_the_type_of_a_product_is_read_from_its_name(name: str, brand: str, kind: str) -> None:
    assert kind in product_traits(name, brand).types


def test_memories_colours_and_countries_of_one_model_are_one_model() -> None:
    first = product_traits("iPhone 18 Pro 256GB Black", "Apple", "JP")
    second = product_traits("Apple iPhone 18 Pro 1TB Silver", "Apple", "IT")
    assert first.model == second.model
    assert first.model != product_traits("iPhone 18 Pro Max 256GB Black", "Apple").model


def test_the_supplier_s_group_hints_at_a_silent_name() -> None:
    assert not product_traits("Mystery Box", "NoName").types
    assert product_traits("Mystery Box", "NoName", "", ("Телефоны",)).types == {"phone"}


@pytest.mark.parametrize(
    ("name", "group", "kind"),
    [
        # Слово из середины описания слабее группы самого поставщика.
        ("Rikor NEURO 5 Core i5 1235U/16Gb/512Gb SSD", "Ноутбуки", "laptop"),
        ("Micro SecureDigital 128Gb Netac + Adapter", "Карта памяти", "storage"),
        ("Xiaomi Ergo Office Desktop EU BHR8940EU", "Саундбар", "speaker"),
        # Линейка модели сильнее неточной группы.
        ("Apple AirPods Pro 3", "Смартфоны", "headphones"),
        ("iPhone 18 Pro Silicone Case Black", "iPhone", "case"),
    ],
)
def test_the_group_corrects_only_an_uncertain_name(name: str, group: str, kind: str) -> None:
    assert kind in product_traits(name, "", "", (group,)).types


def test_a_group_of_an_unknown_kind_silences_a_chance_word() -> None:
    name = "TP-LINK TL-SG108 неуправляемый 8x1000BASE-T, metal case"
    assert not product_traits(name, "TP-LINK", "", ("Коммутатор",)).types
    assert product_traits(name, "TP-LINK", "", ("TP-LINK",)).types


@pytest.mark.parametrize("name", ["Для iPhone", "휴대폰용", "Untuk ponsel", "Для телефонов"])
def test_a_category_for_devices_is_not_the_devices(name: str) -> None:
    (label,) = category_traits(name)
    assert (label.types, label.target) == (frozenset({"accessories"}), "phone")


@pytest.mark.parametrize(
    "name",
    [
        "Phones", "Téléphones", "Handys", "Смартфоны", "Telefoons", "Telefoni", "Teléfonos",
        "Telefones", "هواتف", "Telefonlar", "휴대폰", "फोन", "Điện thoại", "手机",
        "スマートフォン", "Ponsel",
    ],
)  # fmt: skip
def test_a_category_of_phones_is_read_in_every_language(name: str) -> None:
    assert [label.types for label in category_traits(name)] == [frozenset({"phone"})]


def test_a_category_that_joins_two_names_accepts_either() -> None:
    assert len(category_traits("Xiaomi/Poco")) == 2


def test_a_column_s_group_is_its_name() -> None:
    group = group_of_column("  Смарт   Часы ")
    assert group is not None
    assert (group.external_id, group.path) == ("смарт часы", ("Смарт Часы",))
    assert group_of_column("  ") is None
    long = group_of_column("я" * 500)
    assert long is not None
    assert len(long.external_id) == MAX_NAME
