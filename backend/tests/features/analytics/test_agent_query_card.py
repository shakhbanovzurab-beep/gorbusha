"""What the model is told about the analytics tables is what its queries can read, and the
totals of an answer are counted for it."""

import re
import uuid

from gorbusha.features.analytics.channels.agent_query import QueryArgs, query_tool
from gorbusha.features.analytics.channels.agent_query_card import CARD, TABLES_NAMED
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.analytics.test_agent_query import context, ports, seed_store
from tests.harness.database_access import DatabaseAccess


def columns_of(described: str) -> list[str]:
    """The column names of one table's line, without the notes in brackets."""
    return [name.strip() for name in re.sub(r"\([^)]*\)", "", described).split(",")]


async def test_every_table_and_column_of_the_card_exists_on_its_side(db: DatabaseAccess) -> None:
    store, user, offers = await seed_store(db)
    tool = query_tool(db.transactions, ports())
    sides = {
        AccountKind.STORE: context(store, user),
        AccountKind.SUPPLIER: context(offers[0][0], uuid.uuid4()),
    }

    for kind, side in sides.items():
        for tables in TABLES_NAMED[kind]:
            for table, described in tables.items():
                assert f"{table}: {described}" in CARD
                sql = " ".join(("SELECT", ", ".join(columns_of(described)), "FROM", table))
                answer = await tool.run(QueryArgs(sql=sql), side)
                assert answer.output is not None
                error = (answer.output.error, answer.output.error_detail)
                assert error == (None, None), f"{kind.value} {table}: {error}"


async def test_the_card_s_day_and_window_run_as_they_are_written(db: DatabaseAccess) -> None:
    store, user, _offers = await seed_store(db)
    answer = await query_tool(db.transactions, ports()).run(
        QueryArgs(
            sql=(
                "WITH bounds AS (SELECT (now() AT TIME ZONE 'Europe/Moscow')::date AS today) "
                "SELECT count(*) FILTER (WHERE (s.occurred_at AT TIME ZONE 'Europe/Moscow')::date "
                "> b.today - 30)::int AS recent FROM bounds b LEFT JOIN sales s "
                "ON s.status = 'paid' GROUP BY b.today"
            )
        ),
        context(store, user),
    )
    assert answer.output is not None
    assert (answer.output.error, answer.output.rows) == (None, [{"recent": 0}])


async def test_an_answer_of_several_rows_carries_the_sums_of_its_numbers(
    db: DatabaseAccess,
) -> None:
    store, user, _offers = await seed_store(db)
    tool = query_tool(db.transactions, ports())

    async def totals(sql: str) -> dict[str, float]:
        answer = await tool.run(QueryArgs(sql=sql), context(store, user))
        assert answer.output is not None
        assert answer.output.error is None
        return answer.output.column_totals

    mixed = await totals(
        "SELECT name, money, units, ok "
        "FROM (VALUES ('a', 10.1, 1, true), ('b', 0.2, NULL, false)) AS t(name, money, units, ok)"
    )
    assert mixed == {"money": 10.3, "units": 1.0}
    assert await totals("SELECT 5 AS n") == {}
