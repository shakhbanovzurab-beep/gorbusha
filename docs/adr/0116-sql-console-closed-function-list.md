# ADR 0116 — The SQL console calls only listed functions, and its answer is limited

- **Status:** accepted by the owner on 2026-12-23 with the platform audit
  ([report](../qa/platform-audit-2026-12-23.md)).
- **Amends:** [ADR 0098](0098-leo-operational-assistant.md) LO-D4 and G1.6 of
  [the catalogue plan](../gorbusha/07-G1-CATALOG.md).

## Context

The catalogue's console and Leo's SQL tools run a person's own SQL. The guard allowed listed tables
and refused a list of dangerous functions. PostgreSQL has thousands of functions, and several run SQL
given to them as text, where the guard does not see the table names. Through them a signed-in account
could read tables outside the list and change the setting that row-level security reads the account
from, and so see another company's rows. An escape string (`E'\''`) hid a call from the guard as well.

Separately, functions with the owner's rights did not fix the place of temporary objects in
`search_path`, so a temporary table could stand in for a real one inside them.

## Decision

1. **The list says what is allowed, not what is forbidden.** `core/db/sql_functions.py` names every
   function a statement may call: arithmetic, text, dates, aggregates, windows, JSON. Any other call is
   refused with the function's name, whatever its schema or quoting.
2. **Strings are plain.** Escape strings (`E'…'`) are refused, as dollar quoting already was.
3. **An answer is at most 4 MB**, measured in the database before a byte is sent.
4. **A write from the console rebuilds the listings** through the same event as a saved markup rule.
5. **Every `SECURITY DEFINER` function fixes its `search_path` and names `pg_temp` last.** A test reads
   the catalogue of the migrated database and fails on a function that does not.

## Consequences

- A useful function that is missing from the list is refused until it is added there. Adding one
  requires checking that it does not run SQL, read files or settings, or call out of the database.
- `tests/features/catalog/test_sql_escape.py` keeps every way out that the audit found.
