"""The console never leaves its account and its tables, whatever the statement hides (SEC-SQL).

Each statement here reached another tenant's rows, a table outside the allowlist or the
process's memory before the guard had a closed list of functions, read escape strings and
limited the answer in bytes.
"""

import uuid

import pytest
import sqlalchemy as sa

from gorbusha.core.db.sql_functions import ALLOWED_FUNCTIONS, unlisted_call
from gorbusha.core.db.sql_guard import SqlRefusalError, validated
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.sql_query import SqlRunner, StoreSqlRunner
from tests.features.catalog.test_sql import seed
from tests.features.catalog.test_sql_writes import console
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

ESCAPES = {
    "SQL in a string, another table": (
        "SELECT query_to_xml_and_xmlschema('select email from users', true, true, '')::text",
        "function_not_allowed",
    ),
    "SQL in a string, another account": (
        "SELECT query_to_xml_and_xmlschema('select set_config(''app.org_id'', ''{other}'', true)',"
        " true, true, '')::text",
        "function_not_allowed",
    ),
    "SQL in a text search rewrite": (
        "SELECT ts_rewrite('a'::tsquery, 'select ''a''::tsquery, "
        "plainto_tsquery(''simple'', set_config(''app.org_id'', ''{other}'', true))')::text",
        "function_not_allowed",
    ),
    "a call behind an escape string": (
        "SELECT E'\\'' AS a, set_config('app.org_id', '{other}', true) AS b, ' ' AS c",
        "token_unexpected",
    ),
    "a call behind a continued escape string": (
        "SELECT E'a'\n'\\'' AS a, set_config('app.org_id', '{other}', true) AS b, ' ' AS c",
        "token_unexpected",
    ),
    "a slice's function past row-level security": (
        "SELECT workspaces_public_avatar_keys(ARRAY['{other}']::uuid[])",
        "function_not_allowed",
    ),
    "a call that looks like a WITH name": (
        "SELECT * FROM vendors, LATERAL ts_stat(name) AS (word text, ndoc int, nentry int)",
        "function_not_allowed",
    ),
    "the schema as XML": (
        "SELECT schema_to_xml_and_xmlschema('public', true, true, '')::text",
        "function_not_allowed",
    ),
}


@pytest.mark.parametrize("name", sorted(ESCAPES))
async def test_a_statement_cannot_leave_its_account(
    db: DatabaseAccess, run_slot: RunSlot, name: str
) -> None:
    del run_slot
    org, other = await seed(db), await seed(db)
    statement, code = ESCAPES[name]
    sql = statement.replace("{other}", str(other))

    for runner in (console(db), SqlRunner(db.transactions), StoreSqlRunner(db.transactions)):
        answer = await runner.run(org, sql)
        assert (answer.error, answer.rows) == (code, [])


async def test_an_answer_too_large_for_the_process_stays_in_the_database(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    runner = SqlRunner(db.transactions)

    cell = await runner.run(org, "SELECT repeat('x', 20000000) AS big")
    rows = await runner.run(org, "SELECT repeat('x', 10000) FROM generate_series(1, 900)")
    fits = await runner.run(org, "SELECT repeat('x', 1000) FROM generate_series(1, 900)")

    assert (cell.error, cell.rows) == ("result_too_large", [])
    assert (rows.error, rows.rows) == ("result_too_large", [])
    assert fits.error is None
    assert len(fits.rows) == 900


async def test_ordinary_statements_keep_their_answer(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    runner = SqlRunner(db.transactions)

    empty = await runner.run(org, "SELECT name FROM vendors WHERE name = 'nobody'")
    nulls = await runner.run(org, "SELECT NULL::text AS a, NULL::int AS b")
    colon = await runner.run(org, "SELECT ':name' AS a, '100%' AS b, 'a::b' AS c")
    capped = await SqlRunner(db.transactions, max_rows=3).run(
        org, "SELECT n FROM generate_series(1, 9) AS g(n) ORDER BY n DESC"
    )

    assert (empty.error, empty.columns, empty.rows) == (None, ["name"], [])
    assert nulls.rows == [[None, None]]
    assert colon.rows == [[":name", "100%", "a::b"]]
    assert (capped.rows, capped.truncated) == ([[9], [8], [7]], True)


@pytest.mark.parametrize(
    "statement",
    [
        "WITH totals(vendor, offers) AS (SELECT vendor_id, count(*) FROM product_offers GROUP BY 1)"
        " SELECT * FROM totals",
        "WITH a(x) AS (VALUES (1)), b (y, z) AS MATERIALIZED (SELECT 1, 2) SELECT * FROM a, b",
        "SELECT t.a FROM (VALUES (1, 2), (3, 4)) AS t (a, b) WHERE t.a IN (1, 3)",
        "SELECT CAST(price AS numeric(10, 2)), date '2026-01-01', count(*) FILTER (WHERE true) "
        "OVER (PARTITION BY vendor_id) FROM product_offers",
        "INSERT INTO public.vendors (id, name) VALUES (gen_random_uuid(), 'Имя (новое)')",
        "INSERT INTO vendors(id) SELECT gen_random_uuid()",
        "SELECT name AS название FROM catalog_products GROUP BY ROLLUP (name)",
        "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY price) FROM product_offers",
    ],
)
def test_the_grammar_of_ordinary_statements_is_not_a_call(statement: str) -> None:
    assert validated(statement, 4000, allow_writes=True) == statement


def test_a_refused_function_is_named_for_the_author() -> None:
    with pytest.raises(SqlRefusalError) as raised:
        validated("SELECT cuont(*) FROM vendors", 4000, allow_writes=False)

    assert (str(raised.value), raised.value.detail) == ("function_not_allowed", "cuont")
    assert unlisted_call("select éset_config (1)") == "éset_config"


async def test_no_allowed_function_belongs_to_a_slice(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    """A slice's helper may read past row-level security: its name must not match the list."""
    del run_slot
    own = sa.text(
        "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname = 'public' AND p.proname = ANY(:names) AND NOT EXISTS ("
        "SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass "
        "AND d.objid = p.oid AND d.deptype = 'e')"
    )
    async with db.transactions.begin(TenancyScope(org_id=uuid.uuid4()), read_only=True) as session:
        found = list(await session.scalars(own, {"names": sorted(ALLOWED_FUNCTIONS)}))
    assert found == []
