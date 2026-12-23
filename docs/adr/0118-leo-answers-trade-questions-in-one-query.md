# ADR 0118 — A trade question reaches its numbers in one round

- **Status:** accepted on 2026-12-23 within the owner's order for
  [the engine package](../plan/packages/LEO-engine.md), which holds every measurement.
- **Amended by:** [ADR 0121](0121-leo-s-numbers-come-counted-and-dated.md): the query adds up only the
  columns the model names, and a result carries the dates of its windows.
- **Amends:** [ADR 0068](0068-leo-agent-slice.md) AG-D7 (which toolsets a turn offers), §7.3 of the
  [Leo architecture](../design/leo/ARCHITECTURE.md) (what may exceed the tools' segment) and
  [ADR 0116](0116-sql-console-closed-function-list.md) (what a query may read).

## Context

Measured on 47 trade questions after stage 1:

- 25 turns read the analytics handbook before their first query: a round and about 10 000 estimated
  tokens to learn the names of a dozen tables.
- 17 % of turns loaded a toolset, every time one of the account's own trade: a question about sales
  asked on the calendar, about an order asked on the dashboard. Each cost a round.
- Wrong answers were mostly arithmetic the model did itself: the value of a stock, the sum of a chart's
  days, the difference of two margins.
- Some answers could not be right. `analytics.summary` called a store's purchases its revenue and
  answered a supplier's quarter with a month; `catalog.suppliers` left out the phone and the minimum
  order the "Suppliers" page shows; `analytics.breakdown` listed a store's categories with zero money.
- Row-level security chooses rows; which columns of a row a side's query may read was nowhere stated.

## Decision

1. **The query's own description is enough to write it.** The `sql` argument of `analytics.query` carries
   a card under 1 000 tokens: the tables of both sides with their columns, the business day, what counts
   as revenue, margin and purchases, and the advice to answer related questions in one query. The
   handbook stays for the rare column or rule. A test runs every table and column of the card on the side
   it belongs to.
2. **A company's turn always reads its trade.** The reads of analytics, catalogue, orders and messages —
   with sales and goods for a store, stores for a supplier — come with every turn of a company, on top of
   the segment, whatever the page. Their writes still come with the page, with a thread that wrote, or by
   `core.load_toolset`. The other toolsets keep the room they had.
3. **The tool adds up, not the model.** `analytics.query` returns the sums of its numeric columns,
   `inventory.products` the units and the value of everything that matched, `analytics.summary` every
   headline figure with the equal window before it and the change. The policy says that a number in an
   answer is one a tool returned.
4. **A side's query sees that side's columns.** `NarrowedSqlRunner` puts a query of the visible columns in
   the place of `orders` and `order_items`; a statement that names a table with its schema, or closes a
   bracket it did not open, is refused.
5. **`analytics.breakdown` is removed.** Its leaders were merged from daily lists, its chart had a Russian
   title in every language, and one call in 175 used it; the query answers the same exactly.

## Rejected

- Starting a tool while the model is still writing the round: a read takes about 50 ms (24 calls of two
  tools), so nothing a person notices is won, and a round cut short would have run half its calls.
- A card per side of the market: it saves about 300 tokens and makes a tool's schema depend on the
  account, which the registry, the voice session and the prefix cache would all have to know.
- Offering the writes of the trade everywhere too: 4 000 more tokens for the one question in 47 that
  changes something away from its page.

## Consequences

- A company's turn carries more tool schemas and fewer rounds; the input a model call reads stayed the
  same because the handbook left it.
- A new trade toolset is added to `TRADE_TOOLSETS`; a new column a query should know, to the card.
- A column of an order that only one side may see is added to `VISIBLE_COLUMNS` for that side; one that
  is not named there does not exist for a query.
