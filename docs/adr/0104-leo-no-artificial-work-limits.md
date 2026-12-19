# ADR 0104 — Leo works to the end: no artificial call, read or round limits

- **Status:** accepted and implemented on 2026-12-19 by the owner's request after a real
  inventory task stopped at the repeated-read guard with no product moved.
- **Context documents:** [Leo architecture](../design/leo/ARCHITECTURE.md) §7.3, §8.3, §11.1;
  [ADR 0101](0101-leo-long-turns-and-segmented-progress.md),
  [ADR 0103](0103-leo-context-compaction-and-recovery.md).

## Context

A store asked Leo to sort all 871 goods of «Мои товары» across its categories. The category
tree has 87 entries and goods are listed with keyset pagination, so reading the whole
assortment at 50 per page takes 18 successful calls of `inventory.products`. The repeated-read
guard introduced in `25bb027c` warned after six successful calls of one read tool and, at ten,
refused further calls and removed all tools from the next round. Leo stopped after ten pages
with `REPEATED_TOOL_STOP` and answered that a product-list call limit prevented the work.
Even without that guard, the same task could hit the 8-calls-per-round cap, the refusal after
two failures of a tool, or the 100-round no-tools ceiling before finishing all batches and
categories. These guards were artificial task stops, not real resource constraints: context
growth is handled by compaction (ADR 0103), spend and per-call timeouts are handled by the
provider port, and long runs already hand over across bounded segments (ADR 0101).

## Decision

1. **No repeated-read limit.** `ReadRepeats` (`SOFT_REPEATED_READS = 6`,
   `HARD_REPEATED_READS = 10`), its warning and stop notes, its checkpoint state and its
   `tool_repeatedly_called` refusal are removed. The same read tool may be called as many
   times as needed with new arguments or cursors. Exact duplicate calls whose result is
   already in the turn are still refused by the per-run fingerprint, and a failed call
   releases its fingerprint; a write still releases reads of the invalidated toolset. When
   context compaction folds or shrinks a read result out of the model's request, that read's
   fingerprint is released as well (ADR 0103), so the model can call it again to recover data
   that is no longer above instead of looping on `duplicate_call` refusals.
2. **No failed-tool refusal.** A tool that fails returns its typed error result to the model,
   and the model may try it again or adapt; the `tool_failed_repeatedly` refusal and
   `failure_streak` counter are removed. A persistent failure remains the model's to explain.
3. **No per-round call cap.** Every valid call in a model answer runs; `CALLS_PER_ROUND = 8`
   and `too_many_calls` are removed. The existing bulkhead and write scheduler still bound
   concurrency and keep per-target order; only calls cut by a `length` finish or addressing an
   unknown tool are refused.
4. **No hard round ceiling.** `HARD_ROUNDS = 100` / `DEEP_HARD_ROUNDS = 200`, the final
   tool-less round and `LAST_ROUND` are removed. `round_policy` keeps only the soft reminder
   after 4 rounds (8 for "Think longer"), telling Leo to continue unfinished stages and batch
   independent calls. LangGraph keeps a purely technical recursion guard (`STEPS_LIMIT`) that
   no realistic task reaches; segment hand-off resets it, and the loop ends when the model
   answers, pauses on a card or clarification, is stopped, or hits a real platform constraint.
   `WORKFLOW_VERSION` rises to `leo-turn-workflow@2` and the recorded workflow drops
   `max_rounds`, `max_calls_per_round` and `round_limit`.
5. **The policy and inventory tools say so.** `leo-policy@2026-12-19.2` tells Leo there is no
   call, page or round limit: for a large list read every page and repeat batches of changes
   until every item is processed. `inventory.products`, `inventory.edit` and
   `inventory.categories` state the same, and `inventory.categories` has a 12 000-token result
   budget so a tree of ~90 categories arrives whole instead of cut to the first dozen.

## Alternatives considered

- **Raise the repeated-read limit from 10 to 30.** Enough for 871 goods at 50 per page but not
  for a larger store or a tree walk; any fixed number becomes the next task stop. Removed.
- **Keep a high universal guard such as 500 rounds.** Same problem: the agent would still
  describe a limit instead of finishing, and context compaction already bounds the request.
  Only actual constraints remain: spend ceilings, per-call timeouts, cards, cancellation.
- **Remove duplicate-call protection too.** Repeating an identical call adds no new data and
  can loop; exact duplicates are refused with a harmless refusal that tells the model to use
  the result above, a write or a new argument releases the path, and compaction releases a
  read once its result is no longer above. Kept.

## Consequences

- A long store task can page the entire assortment, read the whole category tree, batch goods
  moves in groups of 100 and repeat category edits until every item is processed, across as
  many rounds and worker segments as needed; context compaction keeps each model call in
  budget and checkpoints preserve progress across segments.
- There is no synthetic refusal to finish a task; a broken tool, an unavailable model, a spend
  ceiling or a person's stop still ends or pauses the turn honestly.
- Tests cover paging the same read tool past ten calls, running more than eight calls in a
  round, trying a failing tool again, running past the old 100-round ceiling, and re-reading
  results that compaction folded out of the context.
