# ADR 0120 — Leo changes many goods by one rule, and plans in the conversation

- **Status:** accepted on 2026-12-23 within the owner's order for
  [the engine package](../plan/packages/LEO-engine.md), which holds every measurement.
- **Amends:** [ADR 0106](0106-leo-execution-architecture.md): its decisions 1, 3 and 4 (the durable task
  plan, the `coordination` toolset, the isolated subagent) are withdrawn; decision 6 (the taxonomy
  executor) gets a stricter meaning of "complete".

## Context

- `core.plan` and `core.delegate` were never called: 0 calls in 13 days of production, 0 in every
  evaluation. They sat in a toolset the model had to load first. Offered with every turn in a trial, the
  plan was still called 0 times in 6 runs of three long tasks, and the tasks ended in the same rounds,
  time and rows as without it. A request with six parts was finished 3 times of 3 without any plan.
- A price rise over a store was as many model-written changes as there are goods: 201 goods took 7
  rounds and 24–44 s, and a thousand could not fit one answer of the model. The model copied every new
  price itself, so each one could be wrong.
- `inventory.build_taxonomy` called its work verified when every good had *some* category. In one run
  20 phone cases stood under "Smartphones", because "iPhone 17" is in the name of a case too, and Leo
  reported success.

## Decision

1. **One rule, one action.** `inventory.edit` takes either a list of `changes` or a `rule`: which goods
   (all, by category with its subcategories, supplier, words of the name, stock, except named SKUs) and
   one change (a percent, an amount, a markup over cost, with rounding, or a category). The server finds
   the goods, works out every price in decimals and freezes the list when the action is planned; the
   Action Gateway applies it once, in one transaction. The answer says how many goods matched, how many
   had no price to start from, how many now sell below cost and the stock's value before and after.
2. **A rule never means more than it says.** Goods are named by at least one condition, or by
   `everything`. A category or a supplier the store does not have refuses the whole rule instead of
   being ignored.
3. **Complete means nothing is in doubt.** The taxonomy reports how many goods it filed in each category
   and which of the goods it moved fit two of the rules. It is complete by itself only when all goods are
   filed and none of them fitted two; otherwise Leo reads the overlaps and decides. The first fitting rule
   wins, so the answer to an overlap is to put the narrower rule first.
4. **The plan is the conversation.** `core.plan`, `core.delegate` and the `coordination` toolset are
   removed. What a long task needs to survive a new worker or a compaction — its question, the rounds
   played, the writes made, what is complete — is kept by the engine in `agent_run_progress`, not by the
   model's diligence. A checkpoint written with a plan is read without it.
5. **The note after a completed step names the step, not the turn.** It says which part is done and tells
   the model to go on if the request asked for something else.

## Rejected

- Keeping the plan tool in the always-offered `core` toolset: about 400 tokens in every turn for a tool
  the model does not reach for.
- A separate `inventory.reprice` tool: the toolset is at its token limit, and two tools for one intent
  make the choice harder.
- Making the model page through goods in batches: rounds grow with the store, and so does the chance of
  one wrong price.

## Consequences

- The size of the store no longer sets the number of rounds: 1 005 goods are filed in 3 rounds and
  repriced in 2.
- A new kind of mass change is a new field of the rule, planned and frozen the same way.
- The inventory toolset stands at 4 408 of its 4 500 tokens; the next tool there must replace something.
