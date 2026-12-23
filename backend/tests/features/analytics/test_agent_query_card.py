"""What the model is told about the analytics tables is what its queries can read, and the
totals of an answer are counted for it."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.features.analytics.channels.agent_query import QueryArgs, query_tool
from gorbusha.features.analytics.channels.agent_query_card import CARD, TABLES_NAMED
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.analytics.test_agent_query import MOSCOW, context, ports, seed_store
from tests.harness.database_access import DatabaseAccess


def columns_of(described: str) -> list[str]:
    """The column names of one table's line, without the notes in brackets."""
    return [name.strip() for name in re.sub(r"\([^)]*\)", "", described).split(",")]


async def test_every_table_and_column_of_the_card_exists_on_its_side(db: DatabaseAccess) -> None:
    store, user, offers = await seed_store(db)
    tool = query_tool(db.transactions, ports(), MOSCOW)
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
    answer = await query_tool(db.transactions, ports(), MOSCOW).run(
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


async def test_only_the_columns_the_model_names_are_added_up(db: DatabaseAccess) -> None:
    store, user, _offers = await seed_store(db)
    tool = query_tool(db.transactions, ports(), MOSCOW)
    sql = (
        "SELECT name, price, units, ok, word "
        "FROM (VALUES ('a', 10.1, 1, true, 'x'), ('b', 0.2, NULL, false, 'y')) "
        "AS t(name, price, units, ok, word)"
    )

    async def totals(*named: str) -> dict[str, float]:
        answer = await tool.run(QueryArgs(sql=sql, totals=list(named)), context(store, user))
        assert answer.output is not None
        assert answer.output.error is None
        return answer.output.sums_of_these_rows

    assert await totals() == {}, "a price per unit is never added up by itself"
    assert await totals("units") == {"units": 1.0}
    assert await totals("price", "ok", "word", "absent") == {"price": 10.3}


async def test_an_answer_names_the_usual_windows_in_business_days(db: DatabaseAccess) -> None:
    store, user, _offers = await seed_store(db)
    tool = query_tool(db.transactions, ports(), MOSCOW)
    answer = await tool.run(QueryArgs(sql="SELECT 1 AS n"), context(store, user))
    assert answer.output is not None
    today = MOSCOW.date_of(datetime.now(UTC))
    first, before = today - timedelta(days=29), today - timedelta(days=59)

    assert answer.output.windows.startswith(f"today {today}; last 7 days ")
    assert (
        f"last 30 days {first} to {today}, "
        f"the 30 days before {before} to {first - timedelta(days=1)}"
    ) in answer.output.windows


async def test_every_day_of_the_window_comes_back_though_nothing_was_sold(
    db: DatabaseAccess,
) -> None:
    store, user, _offers = await seed_store(db)
    answer = await query_tool(db.transactions, ports(), MOSCOW).run(
        QueryArgs(
            sql=(
                "WITH days AS (SELECT (now() AT TIME ZONE 'Europe/Moscow')::date - d AS day "
                "FROM generate_series(0, 29) AS d) SELECT days.day, "
                "coalesce(a.revenue, 0) AS revenue FROM days "
                "LEFT JOIN analytics_account_daily a ON a.day = days.day ORDER BY days.day"
            ),
            totals=["revenue"],
        ),
        context(store, user),
    )
    assert answer.output is not None
    assert (answer.output.error, answer.output.row_count) == (None, 30)
    assert answer.output.sums_of_these_rows == {"revenue": 0.0}
