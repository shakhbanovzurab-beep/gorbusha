"""Numbers are read in every way the platform's languages write them."""

import pytest

from tests.evals.leo.numbers import says, ungrounded


@pytest.mark.parametrize(
    "text",
    ["1 311 300 ₽", "1\u00a0311\u00a0300,00", "1.311.300,00 €", "1,311,300", "13,11,300",
     "1,31 млн ₽", "1.3 million", "131.13万", "١٬٣١١٬٣٠٠", "1311300.00"],
)  # fmt: skip
def test_one_figure_is_the_same_in_every_writing(text: str) -> None:
    assert says(f"Total: {text}.", 1_311_300)


@pytest.mark.parametrize("text", ["1 311 400", "1,4 млн", "131 130", "12.12.2026"])
def test_another_figure_is_another(text: str) -> None:
    assert not says(text, 1_311_300)


def test_a_product_name_does_not_swallow_the_number_beside_it() -> None:
    assert says("Apple iPhone 17 256GB", 256)


def test_a_share_is_not_a_date_and_a_date_is_not_a_share() -> None:
    assert says("a markup of 3.48% (2,000 ₽)", 3.48)
    assert says("наценка 3.12%", 3.12)
    assert not says("с 03.12 по 23.12", 3.12)


def test_a_number_nobody_gave_is_named() -> None:
    read = '{"revenue": 900000, "margin": 60000, "before": 120000}'
    assert ungrounded("Margin 60 000 (6.7%), down 50% from 120 000.", [read]) == []
    assert ungrounded("Margin 61 234, forecast 777 777.", [read]) == ["61 234", "777 777"]


def test_the_total_of_a_tools_column_is_grounded() -> None:
    read = (
        '{"rows": [{"store": "A", "sum": 417500}, {"store": "B", "sum": 2553000}, '
        '{"store": "C", "sum": "595000.00"}]}'
    )
    assert ungrounded("3,565,500 in all", [read]) == []
    assert ungrounded("3,565,900 in all", [read]) == ["3,565,900"]
