"""The identity of an SQL answer's rows (Leo tells new data from the same data by it)."""

from decimal import Decimal

from gorbusha.core.db.sql_query import SqlAnswer


def answer(rows: list[list[object]], *, took: int = 1, truncated: bool = False) -> SqlAnswer:
    return SqlAnswer(["sku", "sold"], rows, None, took, truncated)


def test_the_same_rows_have_one_key_in_any_order_and_after_any_time() -> None:
    rows: list[list[object]] = [["A", Decimal("3.5")], ["B", None]]

    assert answer(rows).data_key() == answer(rows[::-1], took=900).data_key()


def test_other_rows_or_a_cut_answer_have_another_key() -> None:
    whole = answer([["A", 3]])

    assert whole.data_key() != answer([["A", 4]]).data_key()
    assert whole.data_key() != answer([]).data_key()
    assert whole.data_key() != answer([["A", 3]], truncated=True).data_key()
