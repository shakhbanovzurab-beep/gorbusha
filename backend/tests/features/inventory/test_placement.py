"""Filing suppliers' goods into trees of different shapes (ADR 0128): names in, category out."""

import uuid
from collections.abc import Mapping
from typing import Any

import pytest

from gorbusha.features.catalog.contracts.traits import GoodTraits
from gorbusha.features.catalog.domain.traits import product_traits
from gorbusha.features.inventory.application.category_tree import CategoryNode
from gorbusha.features.inventory.domain.filing import Filing, line_rule, model_rule
from gorbusha.features.inventory.domain.placement import Doubt, Origin, Shelves

type Tree = Mapping[str, Any]

BY_BRAND: Tree = {
    "Apple": {
        "iPhone": {"iPhone 18": {}, "iPhone 18 Pro": {}, "iPhone 18 Pro Max": {}, "iPhone 17": {}},
        "MacBook": {"MacBook Air": {}, "MacBook Pro": {}},
        "AirPods": {},
        "Чехлы": {},
        "Apple Watch": {},
    },
    "Samsung": {"Смартфоны": {}, "Планшеты": {}},
}
BY_TYPE: Tree = {
    "Каталог": {
        "Смартфоны": {
            "Apple": {"iPhone 18 Pro": {}, "iPhone 17": {}},
            "Samsung": {"Galaxy S": {}, "Galaxy A": {}},
            "Xiaomi": {},
        },
        "Ноутбуки": {},
        "Наушники": {},
        "Аксессуары": {},
    }
}
FLAT: Tree = {"Phones": {}, "Watches": {}, "Для дома": {}}
SERIES: Tree = {
    "Samsung": {
        "Смартфоны Samsung": {
            "Galaxy A": {}, "Galaxy F": {}, "Galaxy S": {}, "Galaxy S Ultra": {},
            "Galaxy S FE": {}, "Galaxy Z Flip": {}, "Galaxy Z Fold": {},
        }
    }
}  # fmt: skip
UNCLEAR: Tree = {"Новинки": {}, "Apple": {}, "Смартфоны": {}}

GOODS: Mapping[str, str] = {
    "iPhone 18 Pro 256GB Black": "Apple",
    "Apple iPhone 18 Pro Max 1TB Silver (EAC)": "Apple",
    "iPhone 18 128Gb Белый": "Apple",
    "iPhone 17e 128GB Black": "Apple",
    "MacBook Air 13 M5 16/256GB": "Apple",
    "AirPods Pro 3": "Apple",
    "iPhone 18 Pro Silicone Case Black": "Apple",
    "Watch Ultra 3 49mm Titanium Case Ocean Band": "Apple",
    "Galaxy S26 Ultra 12/256GB": "Samsung",
    "Galaxy Tab S11 128GB": "Samsung",
    "Redmi Note 15 8/256GB": "Xiaomi",
    "Dyson V15 Detect": "Dyson",
    "Mystery Box": "NoName",
    # Бренд в своей колонке, а «F/DS» — две SIM-карты, а не серия F.
    "A17 F/DS 8+ 256Gb Black": "Samsung",
    "F07 F/DS 4+ 64Gb Green": "Samsung",
    "S25 B/DS 12+ 256Gb Silver": "Samsung",
    "S25 Ultra B/DS 12+ 1Tb Black": "Samsung",
    "S26 FE B 8+ 128Gb Graphite": "Samsung",
    "Z Fold 8 Ultra B 12+ 256Gb Graphite": "Samsung",
    "Samsung Z Flip 7 FE B 8+ 256Gb Black": "Samsung",
}


def nodes_of(tree: Tree, parent: uuid.UUID | None = None) -> tuple[CategoryNode, ...]:
    """The tree as the store's rows."""
    found: list[CategoryNode] = []
    for name, below in tree.items():
        node = CategoryNode(uuid.uuid4(), name, parent)
        found += [node, *nodes_of(below, node.id)]
    return tuple(found)


def traits_of(name: str) -> GoodTraits:
    return product_traits(name, GOODS.get(name, ""))


def shelves_of(nodes: tuple[CategoryNode, ...]) -> Shelves:
    words = frozenset(word for name in GOODS for word in traits_of(name).words)
    return Shelves(nodes, words)


def path_of(nodes: tuple[CategoryNode, ...], category_id: uuid.UUID | None) -> str:
    by_id, names = {item.id: item for item in nodes}, []
    while category_id is not None:
        names.append(by_id[category_id].name)
        category_id = by_id[category_id].parent_id
    return " / ".join(reversed(names))


@pytest.mark.parametrize(
    ("tree", "name", "path"),
    [
        (BY_BRAND, "iPhone 18 Pro 256GB Black", "Apple / iPhone / iPhone 18 Pro"),
        (
            BY_BRAND,
            "Apple iPhone 18 Pro Max 1TB Silver (EAC)",
            "Apple / iPhone / iPhone 18 Pro Max",
        ),
        (BY_BRAND, "iPhone 18 128Gb Белый", "Apple / iPhone / iPhone 18"),
        # Точной категории нет: товар остаётся в ближайшей верной, а не в соседней.
        (BY_BRAND, "iPhone 17e 128GB Black", "Apple / iPhone"),
        (BY_BRAND, "MacBook Air 13 M5 16/256GB", "Apple / MacBook / MacBook Air"),
        (BY_BRAND, "AirPods Pro 3", "Apple / AirPods"),
        (BY_BRAND, "iPhone 18 Pro Silicone Case Black", "Apple / Чехлы"),
        (BY_BRAND, "Watch Ultra 3 49mm Titanium Case Ocean Band", "Apple / Apple Watch"),
        (BY_BRAND, "Galaxy S26 Ultra 12/256GB", "Samsung / Смартфоны"),
        (BY_BRAND, "Galaxy Tab S11 128GB", "Samsung / Планшеты"),
        (BY_BRAND, "Dyson V15 Detect", ""),
        (BY_TYPE, "iPhone 18 Pro 256GB Black", "Каталог / Смартфоны / Apple / iPhone 18 Pro"),
        (BY_TYPE, "Galaxy S26 Ultra 12/256GB", "Каталог / Смартфоны / Samsung / Galaxy S"),
        (BY_TYPE, "Redmi Note 15 8/256GB", "Каталог / Смартфоны / Xiaomi"),
        (BY_TYPE, "iPhone 18 Pro Silicone Case Black", "Каталог / Аксессуары"),
        (BY_TYPE, "AirPods Pro 3", "Каталог / Наушники"),
        (FLAT, "iPhone 18 128Gb Белый", "Phones"),
        (FLAT, "Watch Ultra 3 49mm Titanium Case Ocean Band", "Watches"),
        (FLAT, "Dyson V15 Detect", "Для дома"),
        (FLAT, "iPhone 18 Pro Silicone Case Black", ""),
    ],
)
def test_one_market_is_filed_into_any_tree(tree: Tree, name: str, path: str) -> None:
    nodes = nodes_of(tree)
    placed = shelves_of(nodes).place(traits_of(name))
    assert path_of(nodes, placed.category_id) == path
    assert (placed.doubt is None) == bool(path)


@pytest.mark.parametrize(
    ("name", "series"),
    [
        ("A17 F/DS 8+ 256Gb Black", "Galaxy A"),
        ("F07 F/DS 4+ 64Gb Green", "Galaxy F"),
        ("S25 B/DS 12+ 256Gb Silver", "Galaxy S"),
        ("S25 Ultra B/DS 12+ 1Tb Black", "Galaxy S Ultra"),
        ("S26 FE B 8+ 128Gb Graphite", "Galaxy S FE"),
        # Своей категории для «Fold Ultra» нет: складной корпус важнее варианта.
        ("Z Fold 8 Ultra B 12+ 256Gb Graphite", "Galaxy Z Fold"),
        ("Samsung Z Flip 7 FE B 8+ 256Gb Black", "Galaxy Z Flip"),
    ],
)
def test_a_name_without_its_brand_finds_its_series(name: str, series: str) -> None:
    nodes = nodes_of(SERIES)
    found = shelves_of(nodes).place(traits_of(name))
    assert path_of(nodes, found.category_id) == f"Samsung / Смартфоны Samsung / {series}"
    assert not found.unread


def test_an_exact_category_of_a_foldable_takes_only_its_variant() -> None:
    nodes = nodes_of({"Galaxy Z Fold 8": {}, "Galaxy Z Fold 8 Ultra": {}})
    shelves = shelves_of(nodes)
    ultra = shelves.place(traits_of("Z Fold 8 Ultra B 12+ 256Gb Graphite"))
    base = shelves.place(product_traits("Z Fold 8 B 12+ 256Gb Black", "Samsung"))
    assert (base.name, ultra.name) == ("Galaxy Z Fold 8", "Galaxy Z Fold 8 Ultra")


def test_two_equal_categories_are_a_doubt_and_not_a_guess() -> None:
    placed = shelves_of(nodes_of(UNCLEAR)).place(traits_of("iPhone 18 128Gb Белый"))
    assert (placed.category_id, placed.doubt, placed.unread) == (None, Doubt.SEVERAL, True)


def test_a_store_without_categories_gets_none() -> None:
    placed = shelves_of(()).place(traits_of("iPhone 18 128Gb Белый"))
    assert (placed.category_id, placed.doubt, placed.unread) == (None, Doubt.NOTHING, False)


def test_a_rule_beats_the_tree_and_a_model_s_answer_only_settles_a_doubt() -> None:
    nodes = nodes_of(UNCLEAR)
    fresh, apple, phones = (item.id for item in nodes)
    good = traits_of("iPhone 18 128Gb Белый")
    dyson = traits_of("Dyson V15 Detect")
    line = line_rule(good)
    assert line is not None
    base = Filing(shelves_of(nodes), {"A": good, "D": dyson})
    assert base.doubtful("A")
    answered = Filing(base.shelves, base.goods, {}, {good.model: phones, dyson.model: phones})
    assert (answered.place("A").name, answered.place("A").origin) == ("Смартфоны", Origin.MODEL)
    # Пылесос в «Смартфоны» не попадёт, что бы ни ответила модель.
    assert answered.place("D").category_id is None
    ruled = Filing(base.shelves, base.goods, {line: apple}, answered.verdicts)
    assert (ruled.place("A").name, ruled.place("A").origin) == ("Apple", Origin.RULE)
    narrow = Filing(base.shelves, base.goods, {line: apple, model_rule(good): fresh})
    assert narrow.place("A").name == "Новинки"
    kept_out = Filing(base.shelves, base.goods, {line: None})
    assert (kept_out.place("A").category_id, kept_out.place("A").doubt) == (None, None)
    assert not kept_out.doubtful("A")


def test_a_category_that_is_gone_is_no_answer() -> None:
    nodes = nodes_of(UNCLEAR)
    good = traits_of("iPhone 18 128Gb Белый")
    filing = Filing(shelves_of(nodes), {"A": good}, {}, {good.model: uuid.uuid4()})
    assert filing.place("A").doubt is Doubt.SEVERAL
