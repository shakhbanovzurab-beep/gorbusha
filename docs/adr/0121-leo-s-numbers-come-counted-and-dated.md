# ADR 0121 — Leo's numbers come counted and dated

- **Status:** accepted on 2026-12-23 within the owner's order for
  [the engine package](../plan/packages/LEO-engine.md), which holds every measurement.
- **Amends:** [ADR 0118](0118-leo-answers-trade-questions-in-one-query.md), decision 3 (what the query adds
  up); §7.3 and §8.3 of the [Leo architecture](../design/leo/ARCHITECTURE.md).

## Context

After stage 2 every automatic check of the trade suite passed, 47 answers of 47. Reading those answers
by eye, and those of this change's first draft, found wrong details; the checks written from that reading
accept 44 and 42 of the same 47. Almost none was an invented number: it came from a tool and was given a
meaning it did not have.

| What the answer said | Why |
|---|---|
| The unsold goods are worth 159 000 ₽ | the query added up every numeric column, prices per unit included |
| "All the revenue is 2 621 000 ₽" | the sum of the five rows a top list returned, under the name `column_totals` |
| A store placed 3 orders; it placed 2 | `count(*)` over orders joined with their lines |
| 5 purchases, one of them cancelled | the status counts of all time beside the figures of a month |
| Nothing was sold at a loss | a margin over all time, for a question about now |
| A window of 27 or 61 days called 30 or 60 | the model worked the dates out itself |
| "Runs out soon": a good with nine months of stock | the model divided stock by sales, unsorted, over goods SQL cannot see |
| Goods that sold last month called unsold | a guess from "out of stock" |

A tool that fails was a second source: asked while one read was broken, Leo gave a full answer by another
route in 2 of 12 trials and counted the window a day off.

## Decision

1. **A sum is asked for by name.** `analytics.query` adds up only the columns the model lists in `totals`,
   and returns them as `sums_of_these_rows`. The server cannot tell a price per unit from money by its
   value; the model that wrote the query can.
2. **A result says over which days it was counted.** `analytics.query` returns the usual windows as dates
   (today, 7 and 30 days, each with the one before), counted by the business calendar.
   A question that names no period, or asks about now, is about the last 30 days; a sale at a loss is a
   line whose price is below its cost, not a margin summed over a good's whole history.
3. **A field's name says its scope.** The model reads names, not output descriptions:
   `all_time_orders_by_status`, `sold_all_time`, `default_markup_value`.
4. **What runs out and what does not sell is the server's to count.** `inventory.products` takes
   `runs_out_days` and `unsold_days`. The pace is the paid sales of the last 30 business days; the answer
   carries units sold, whole days left, the last sale and the last delivery, the most pressing good first,
   with the money in all of them.
5. **An error says what to do next.** The texts of a missing record, a timeout, an outage, a limit and a
   failure name what is known — nothing was read — and the step: another tool that holds the same data, or
   to say that it could not be read.
6. **Text and voice hold the same three rules** as shared constants: numbers come from tools, facts come
   before conclusions, a failed read is not an empty one. The text policy adds: answer what was asked and
   stop.
7. **Answers are read, then the reading becomes a check.** The suite rejects a "30 days" of another
   length, a sum of prices per unit, rows counted as orders and the sum of a list called the total; and a
   lone "4" no longer passes for 4 466 600.

## Rejected

- **Reasoning on hard questions.** Three causal questions with high effort: right 3 of 3, as without it;
  first text after 14.7 s instead of 4.9 s, 2.6 times the cost. `turn.effort` stays off
  ([ADR 0069](0069-decision-layer-slice.md): no reference set, and controlled determinism is on).
- **A model that checks the answer.** What reading found was a wrong meaning of a right number, which a
  second model sees no better than the first; naming the number right removed it.
- **Stock as a table of `analytics.query`.** It would be a second copy, in SQL, of the rules that count a
  store's stock, and a migration; the goods tool already has them.

## Consequences

- An output field of a tool is named for a reader who sees nothing but the name.
- The inventory toolset stands at 4 490 of its 4 500 tokens: the next field there must replace something.
- Sales of one SKU written in two cases are added together. Until now the last one replaced the others,
  and the stock of "My products" was too high for such a good.
