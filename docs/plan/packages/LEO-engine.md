# LEO-engine — the turn, its context and its tools

The work log of [the package's prompt](../prompts/LEO-engine.md): what was measured, what was
changed and by how much it moved, what was tried and taken back. Every number here was measured;
an expected result is never written as a measured one.

Model of every live run, unless a line says otherwise: `deepseek/deepseek-v4.1-flash-1214` through
Morph, reasoning off, temperature 0 — what production runs.

## How it is measured

[`backend/tests/evals/leo/`](../../../backend/tests/evals/leo) plays Leo over the real platform: the
real admission, run engine, tools, row-level security and a seeded test database; only sign-in,
the plan and the queue's transport are doubles. A made-up store, four suppliers and their orders
have one known truth, computed from the same lines the seeding writes.

| Suite | What it holds | How it is judged |
|---|---|---|
| Trade | 47 scenarios for a store and a supplier in ru and en; 6 of them in all 16 languages | numbers, names, tools, cards, the answer's language, and any number no tool gave (`numbers.py`); no model judges |
| Long tasks | filing 201 goods, repricing 20 and 201 goods, one purchase from the cheapest of four suppliers | the rows in the database when Leo says it is done |
| Failures | the provider failing before and at every attempt, a rate limit, a tool that falls or hangs, a card refused, a card approved three times at once | the end the person sees, and how many orders exist |

```bash
# from backend/: free, scripted model
uv run --env-file ../.env pytest -q tests/evals/leo
# live: spends the key's money, stops at the budget
uv run --env-file ../.env python -m tests.evals.leo.live --report /tmp/leo --budget 0.10 --long all
```

The bench runs the worker in the test's process, so a turn's queue pickup is not in its times.

## Stage 0 — the baseline, on unchanged engine code (2026-12-23)

Trade suite, 47 scenarios, Russian, five at once; long tasks one by one.

| Figure | Baseline | Target |
|---|---|---|
| Right tools chosen | 100 % | ≥ 97 % |
| Right answers | 91.5 % (43 of 47) | ≥ 95 % |
| Answers with a number no tool gave | 2 of 47 | 0 |
| Turns that had to load a toolset | 27.7 % | ≤ 5 % |
| Rounds: median, p95, longest | 4, 27, 51 | ≤ 3, ≤ 6 |
| First event, p95 | 0.25 s | ≤ 0.15 s |
| First text, one tool round (7 turns): p50, p95 | 1.7 s, 2.0 s | ≤ 3.5 s, ≤ 6 s |
| First text, every turn: p50, p95 | 4.1 s, 39.2 s | — |
| Platform overhead without pickup: p50, p95 | 0.76 s, 2.84 s | p95 ≤ 0.5 s |
| Input read from the provider's cache | 82.8 % | — |
| Input tokens a turn, mean | 115 168 | — |
| Cost of the suite | 0.0834 USD | ≤ +10 % |
| Long tasks, rows right, nobody said "continue" | 4 of 4 (3–7 rounds, 5–24 s) | ≥ 95 % |

No turn of the suite went without a tool, so "first text without tools" has no sample yet.

Production's own metrics and log metadata over the 13 days before agree with the bench on what is
wrong: turns of 24 to 212 rounds, the longest never stopped by the stall monitor; up to 16
`core.load_toolset` calls in a row; the memory recall never once finishing inside its deadline.

### Where the seconds and the wrong answers come from

1. **A turn does not know when it is done.** 5 of 47 turns took 15 to 51 rounds and held most of the
   suite's time and money. The answer was in the context by the 4th round. From the 5th round on the
   server's note told the model to "continue with the next necessary steps … do not stop halfway".
   Replaying the same recorded contexts with a note that asks whether the data is enough: at round 5
   the model answers in 4 of 4 contexts instead of 1 of 4, at round 8 in 4 of 4 instead of 0 of 4.
   Neither a higher temperature nor light reasoning ended the loop by itself.
2. **The stall monitor counts motion, not news.** A repeated call is refused, but any other call
   beside it — loading one more toolset, the same query with its rows in another order, one more
   empty search — resets the counter.
3. **The analytics handbook costs one or two rounds and 10 000 estimated tokens** in nearly every
   analytical turn, before the first query.
4. **A toolset the page did not bring costs a round**, and turns ask about sales from any page.
5. **Before the first model call** the platform spends 0.5–0.7 s; between rounds only 0.03–0.12 s.
6. **Sums the model adds itself are wrong**: both ungrounded totals came from adding a chart's days.
7. A product whose margin fell only because fewer were sold is left out when Leo explains a margin.

### Decisions

- The suite's checks are code, not a model: a judge model costs money on every run and cannot see
  an invented number better than arithmetic over the tools' results does.
- The bench sends the interface's language with each question, as the cabinet does. The first runs
  did not, and their "wrong language" was the bench's mistake, not Leo's.
- Histogram tails are longer (overhead to 30 s, first word to 120 s): production's p95 stood in the
  last bucket. New: `gorbusha_agent_turn_rounds`, `gorbusha_agent_toolset_loads_total{toolset}`.

## Stage 1 — repairs (2026-12-23)

Decisions: [ADR 0117](../../adr/0117-leo-engine-knows-when-it-is-done.md).

Trade suite, the same 47 Russian scenarios, five at once. "Note" is the change of the notes and of
what counts as progress; "+ memory" adds the recall repair and the rest of the stage.

| Figure | Stage 0 | Note | + memory | Target |
|---|---|---|---|---|
| Rounds: median, p95 | 4, 27 | 3, 5 | 3, 5 | ≤ 3, ≤ 6 |
| First text, every turn: p50, p95 | 4.1 s, 39.2 s | 4.3 s, 8.5 s | 3.2 s, 6.4 s | — |
| First text, one tool round: p50, p95 | 1.7 s, 2.0 s | 2.1 s, 3.0 s | 1.6 s, 1.9 s | ≤ 3.5 s, ≤ 6 s |
| Before the first model call, p50 | 0.46 s | 0.46 s | 0.14 s | — |
| Platform overhead without pickup: p50, p95 | 0.76 s, 2.84 s | 0.64 s, 1.03 s | 0.37 s, 0.85 s | p95 ≤ 0.5 s |
| Right answers | 43 of 47 | 45 of 47 | 42 of 47 | ≥ 95 % |
| Answers with a number no tool gave | 2 | 1 | 3 | 0 |
| Turns that had to load a toolset | 27.7 % | 17.0 % | 17.0 % | ≤ 5 % |
| Input tokens a turn, mean | 115 168 | 40 331 | 40 316 | — |
| Cost of the suite | 0.083 USD | 0.036 USD | 0.035 USD | ≤ +10 % |

Rounds, time and cost moved far beyond the noise. Right answers did not: 42 to 45 of 47 is one run's
spread, and what is wrong is mostly a sum the model added itself (stage 4).

Long tasks after the note: 4 of 4 right in the database, 3 to 7 rounds; the note does not cut work short.

| Repair | Why it was broken | Proof |
|---|---|---|
| The note from the third round | it told a finished turn to go on | of 19 replayed rounds of four loops 11 now answer, 1 did before; the six worst questions took up to 51 rounds and now take 4–5, all six right |
| Progress by content | another wording of the same empty search was "news" | `test_other_words_that_find_nothing_new_end_in_an_answer` |
| Recall | a 0.35 s deadline for a 0.43–0.78 s call, and the "nothing held" mark set only after success | 40 timed calls; `test_a_small_memory_is_given_whole_without_asking_the_provider` |
| A silent model | after 45 s of silence the turn failed and the next model was never asked | first pieces of 776 rounds: p99 2.3 s, longest 7.2 s; `test_first_piece.py` |
| Attachments in history | a boundary random per turn broke the prefix cache | `test_an_earlier_question_s_attachments_read_byte_for_byte_the_same_on_every_turn` |
| `catalog.query` errors | counted as successful reads | its `error_field` |

Tried and taken back: `tool_choice: none` at the stop — no better than withholding the tools (21 of 21
replays answer either way).

Not a regression, but recorded: `test_one_agent_worker_answers_48_turns_at_once_within_the_budgets`
fails now and then on this host with the old code too (2 of 8 runs alone; 2 of 10 with the new). Processor time
a turn is the same, 196 and 195 ms.

## Stage 2 — speed (2026-12-23)

Decisions: [ADR 0118](../../adr/0118-leo-answers-trade-questions-in-one-query.md).

The same 47 Russian scenarios, five at once, on the same model. The two runs of this stage are the
new tools as first written and, after their texts were cut to fit the segment, as committed.

| Figure | Stage 0 | Stage 1 | Stage 2, first | Stage 2, committed | Target |
|---|---|---|---|---|---|
| Rounds: median, p95 | 4, 27 | 3, 5 | 2, 4 | 2, 4 | ≤ 3, ≤ 6 |
| First text, every turn: p50, p95 | 4.1 s, 39.2 s | 3.2 s, 6.4 s | 2.4 s, 4.8 s | 2.4 s, 5.6 s | — |
| First text, one tool round (25 turns; 7 at stage 0): p50, p95 | 1.7 s, 2.0 s | 1.6 s, 1.9 s | 1.5 s, 3.2 s | 1.6 s, 2.7 s | ≤ 3.5 s, ≤ 6 s |
| Turns that had to load a toolset | 27.7 % | 17.0 % | 0 | 0 | ≤ 5 % |
| Right answers | 43 of 47 | 42 of 47 | 47 of 47 ¹ | 47 of 47 | ≥ 95 % |
| Answers with a number no tool gave | 2 | 3 | 0 | 0 | 0 |
| First event, p95 | 0.25 s | 0.20 s | 0.18 s | 0.26 s | ≤ 0.15 s |
| Platform overhead without pickup: p50, p95 | 0.76 s, 2.84 s | 0.37 s, 0.85 s | 0.28 s, 0.58 s | 0.37 s, 0.85 s | p95 ≤ 0.5 s |
| Input tokens a turn, mean | 115 168 | 40 316 | 31 514 | 29 399 | — |
| Cost of the suite | 0.083 USD | 0.035 USD | 0.024 USD | 0.020 USD | ≤ +10 % |

¹ 46 by the checker of that day, which refused an average with its kopecks; the question now expects
the exact quotient.

The first event and the overhead are measured beside production on a machine of two busy cores, five
turns at once, so they move with the machine. The same turn on a warm process with the scripted model,
one at a time, 30 turns: first event 0.043 s at p50 and 0.053 s at p95, overhead 0.157 s and 0.188 s.
Stage 6 measures them under a load of its own.

| Change | What it removed |
|---|---|
| The schema card in the query's own argument | the handbook round: 25 of 47 turns before, none now |
| The trade reads with every turn of a company | the toolset round: 17 % of turns before, none now |
| Totals from the tool: a query's columns, the stock's value, the period before | the model's own sums, the source of every invented number seen |
| `analytics.summary` names purchases and sales apart, a supplier's quarter is 90 days | answers that could not be right |
| `catalog.suppliers` gives the phone, the contact and the minimum order | a refusal to a question the page answers |
| `comment` allowed in a query | every query that read an order's comment was refused as if it were SQL's `COMMENT` |
| Schemas without the titles Pydantic makes of names | 8 % of the tokens of all 139 schemas |
| `analytics.breakdown` removed | one call in 175; the query answers it exactly |

Tried and not built: starting a tool while the round is still being written. A read takes 40–60 ms (24
calls of two tools), so there is nothing to win.

Not done: a faster model for simple turns beside a stronger one for hard ones. The targets are met with
the model of today; the comparison needs money the key does not have, and the choice is the owner's.

Repaired on the way: stage 1 lowered the stall stop from 12 rounds to 6 and left two inventory tests
with the old numbers; they now read the thresholds themselves.

Long tasks: 3 of 4 right. `file_goods` filed 20 phone cases under Smartphones and reported success: the
tool calls a shelf "verified" when every good has *some* category. Stage 3 takes it up.

## Stage 3 — planning and long tasks (2026-12-23)

Decisions: [ADR 0120](../../adr/0120-leo-changes-many-goods-by-one-rule.md).

Each task is asked once by a person who only approves cards and never says "continue"; the rows of the
database say whether it is right. Same model, same machine.

| Task | Before: right, rounds, time, cost | After | Runs after |
|---|---|---|---|
| File 201 goods into the store's categories | 2 of 3; 3; 4.4 s; 0.001 USD | right; 3; 4.4 s; 0.001 USD | 6 of 6 |
| Raise one category by 10 % | 3 of 3; 3; 6.5 s; 0.001 USD | right; 3; 2.8 s; 0.001 USD | 1 of 1 |
| Raise all 201 goods by 5 % | 3 of 3; 7; 24–44 s; 0.005 USD | right; 2; 2.3 s; 0.0002 USD | 1 of 1 |
| File 1 005 goods | not asked | right; 3; 5.2 s; 0.002 USD | 2 of 2 |
| Raise 1 005 goods by 5 % | not asked; one change per good did not fit an answer | right; 2; 3.0 s; 0.001 USD | 2 of 2 |
| Tidy up: file, raise one category, mark up another, count | not asked | right; 5; 6.3 s; 0.001 USD | 6 of 6 |
| A list of six different things | not asked | right; 6–9; 8.5–11.3 s; 0.002 USD | 4 of 4 |
| Buy four goods, each from the cheapest supplier in stock | 3 of 3; 3–4; 5.5 s; 0.001 USD | right; 3–4; 4.4–6.1 s; 0.001 USD | 5 of 5 |

"Before" is stages 0 to 2. After: 27 of 27 right, six of them from the trial that offered the plan tool in
every turn. The sample is small: with no failure in 27 the true rate is above 89 % at 95 % confidence;
stage 6 adds runs.

| Change | Why |
|---|---|
| `inventory.edit` takes a rule | the model wrote every price of every good itself; the server now finds the goods and works the prices out |
| The taxonomy names overlaps and counts each category | "verified" meant "every good has some category", so 20 cases under Smartphones were reported as success |
| `core.plan`, `core.delegate`, `coordination` removed | 0 calls in 13 days of production; offered with every turn, 0 calls in 6 runs, and the same rounds, time and rows as 6 runs without |
| The note after a completed step names the step | it told the model to answer now, with the rest of the request undone |
| The compact view of a category includes its subcategories | the reads and the writes disagreed on what a category holds |

**A worker that dies.** `tests/evals/leo/test_lost_worker.py` kills the worker after the new prices are
stored and before that is written down. The platform's own sweep hands the run to another worker: the
write runs again under the same key, the ledger gives back the stored outcome, the prices are raised
once, the model is not asked again for a change it already chose, and the person reads the answer.
Compaction in the middle of paged writes is covered by `test_long_context_progress.py`.

Caught on the way: the first version of the rule ignored a category it did not know and would have changed
every good; its tests found it, and an unknown name now refuses the rule.

## Stage 4 — accuracy (2026-12-23)

Decisions: [ADR 0121](../../adr/0121-leo-s-numbers-come-counted-and-dated.md).

The automatic checks stood at 47 of 47 after stage 2, so the answers were read by eye. What the reading
found became new checks, and the kept answers of every earlier run were judged again by them.

| Figure, 47 Russian scenarios, five at once | Stage 0 | Stage 1 | Stage 2 | Stage 4 | Target |
|---|---|---|---|---|---|
| Right, by the checks of that day | 43 | 42 | 47 | 47 | — |
| Right, by today's stricter checks | 40 | 39 | 44 | 47 (100 %) | ≥ 95 % |
| Right tool chosen | — | — | — | 100 % | ≥ 97 % |
| Answers with a number no tool gave | 2 | 3 | 0 | 0 | 0 |
| Answers where the model did its own sum | 21 | 18 | 4 | 3, all right | — |
| Rounds: median, p95 | 4, 27 | 3, 5 | 2, 4 | 2, 4 | ≤ 3, ≤ 6 |
| First text, one tool round: p50, p95 | 1.7 s, 2.0 s | 1.6 s, 1.9 s | 1.6 s, 2.7 s | 1.7 s, 3.6 s | ≤ 3.5 s, ≤ 6 s |
| First text, every turn: p50, p95 | 4.1 s, 39.2 s | 3.2 s, 6.4 s | 2.4 s, 5.6 s | 2.3 s, 8.6 s ¹ | — |
| Platform overhead without pickup: p50, p95 | 0.76 s, 2.84 s | 0.37 s, 0.85 s | 0.37 s, 0.85 s | 0.28 s, 0.65 s | p95 ≤ 0.5 s |
| Input tokens a turn, mean | 115 168 | 40 316 | 29 399 | 27 797 | — |
| Cost of the suite | 0.083 USD | 0.035 USD | 0.020 USD | 0.013 USD | ≤ +10 % |

¹ 5 of the run's 119 model calls waited 5.8–14.8 s for their first token at the provider. Over every run of
this package 0.6 % of 1 454 calls waited longer than 4 s; in production none did in 13 days.

The full run came before the last cut of the tools' texts and before the rule for sales at a loss. After
them seven scenarios that use those texts were asked again, 7 of 7 right, and the loss question four more
times, 4 of 4. No model judges the answers: the judge's target is held by the checks and by reading.
English and the other 14 languages were not asked in this stage: their runs wait for the budget.

| Change | What was wrong |
|---|---|
| A sum only of the columns the model names | "the unsold goods are worth 159 000": prices per unit added up; the sum of a top five called the total |
| The windows as dates in the query's result | a window of 27 or 61 days called 30 or 60 |
| Field names that say their scope | the status counts of all time beside the figures of a month |
| `inventory.products` counts what runs out and what does not sell | the model divided unsorted lists itself; three calls became one, 3 rounds became 2, and the list is complete |
| Errors that name the next step | with one read broken, a full answer by another route in 2 of 12 trials before and 8 of 12 after; the other 4 say plainly what could not be read. Never "nothing found", before or after |
| Three rules shared by text and voice | numbers from tools, facts before conclusions, a failed read is not an empty one |

**A bug in the shop itself.** Sales of one SKU written in two cases were not added together, the last
replaced the rest, and "My products" showed too much stock for such a good. Repaired in the reader the page
and Leo share.

**Tried and not taken.**

- High reasoning effort, three causal questions once each: 3 of 3 right with it and without; first text
  after 14.7 s against 4.9 s, 2.6 times the cost. The sample is small, and the direction of time and cost
  is not in doubt.
- A second model that checks the answer: the mistakes found were right numbers under a wrong name.
- Stock as a table of the query: a second copy of the rules that count it.

**Not measured.** Whether keeping the reasoning between tool rounds helps: it concerns only the turns where
the person asks Leo to think longer, and the comparison waits for the budget. The
decision policies stay off: they have no reference set, which ADR 0069 asks for first.

## Stage 5 — recovery, memory, context (2026-12-23)

Decisions: [ADR 0122](../../adr/0122-leo-s-turn-survives-a-broken-answer-and-a-long-talk.md).

Every failure was first injected into the code as it stood, then again after the change. The model is a
double unless the row says live.

| Failure | Before | After |
|---|---|---|
| The stream breaks in a sentence or in a tool call | `run.failed`, `model_error` | asked again, the half withdrawn, answered |
| The provider's filter cuts the reply | the half recorded as the answer | `model_refused`, the text withdrawn, one call |
| A tool call written as text | recorded as the answer | asked again; `model_empty` if it repeats |
| The answer reaches the token limit | cut, the person writes "continue" | goes on in the same message |
| Valkey away for 1 s in the middle of an answer | the run failed, the stream silent | answered, no event lost or doubled |
| Valkey away past the end of the answer | the same | the end on its return, or the whole answer from the database |
| A tool fails, live, 12 trials (stage 4) | a full answer by another route in 2 | in 8; the other 4 say what could not be read |
| A worker dies in a round | continued from its checkpoint | the same; its tests stay green |

| Memory of a long conversation | Before | After |
|---|---|---|
| The summary itself, live on production's utility model, 3 trials | 34, 51 and 60 words, all cut; 5–7 of 9 facts lost | 190–200 words, 0 of 9 facts lost ¹ |
| An empty, refused or cut summary | replaced the old one | the old one stays |
| Approved and rejected cards | not in the summary | in it |
| Much to fold at once | what was past 12 000 tokens was skipped | folded in portions |
| A long last answer | folded, "sort them" had nothing to sort | stays |

¹ At a limit of 1 500 tokens, where one of the three was cut at the limit. The limit is
now 4 000 and a cut summary is not taken; that last step is checked with the double, not live.

**Recall.** 40 invented facts of a store, 16 questions, the production embedding model, live:

| Rule | Precision | Recall | Facts a turn, median |
|---|---|---|---|
| Floor 0.55, at most 12 (kept) | 0.14 | 0.82 | 12 |
| Floor 0.55, at most 8 | 0.21 | 0.82 | 8 |
| Floor 0.66 | 0.23 | 0.76 | 6 |
| Floor 0.68 | 0.38 | 0.70 | 3 |
| Within 0.08 of the best | 0.36 | 0.76 | 2.5 |

No rule separates needed facts from the rest: their similarities overlap, in this set as in the
measurement of 2026-10-27 in 16 languages. The rule stays: a missed limit costs a wrong order, an unrelated
fact costs a line, all of them at most 600 tokens. A memory of at most 12 confirmed facts is given whole,
with no search at all.

Its time: the question's vector takes 0.43–0.78 s at the provider (40 timed calls, stage 1). The platform's
part at 29 recalls a second, the peak at 100 000 DAU, is 26 ms at p50 and 33 ms at p95: 290 recalls with a
double for the vectors, none late. What memory must obey is held by its own tests, all green: a new
statement replaces the old one, a forgotten fact reaches no turn, and with the switch off nothing is read
or written.

**Seen in production from now on.** `gorbusha_agent_mended_answers_total{reason}` counts the answers the
turn mended by itself: `empty` was asked again, `length` was carried on. The provider port already counts
broken streams, and the turns' outcome already names a refusal.

**Tried and not taken.** A stricter recall floor (above). Another model after a refusal. A fixed number of
continuations: the text itself shows when it stops moving.

**Not verified.** An answer carried on after the token limit was not tried with a live model: the balance
at the provider ended the live runs of this stage. The rule and its stops are held by the double.

## Stage 6 — proof at scale (2026-12-23)

The report for the owner: [docs/qa/leo-engine-2026-12-23.md](../../qa/leo-engine-2026-12-23.md).

**The stand.** `scripts/load/leo_load.py` sends whole turns at a steady rate to the API and one agent
worker, each its own process with production's 512 MB and one core; `leo_model.py` answers for the
provider over HTTP. 200 stores, 40 000 orders, 60 000 sales, histories of 100 messages; every turn runs a
query over the store's sales, then streams its answer. No turn failed: 1 382 admitted, 1 382 answered.
How to repeat it: [the runbook](../../runbooks/load-testing.md#leos-turns).

| Turns a second on one worker | Answer | First event p95 | Platform's time p50, p95 ¹ | Worker's core | Refused |
|---|---|---|---|---|---|
| 1.0 | 800 tokens, 8 s | 85 ms | 125, 177 ms | 14 % | 0 |
| 2.9 — all of 10 000 DAU | 800 tokens, 8 s | 121 ms | 165, 216 ms | 47 % | 0 |
| 3.6 — a worker's part of 100 000 DAU | 800 tokens, 8 s | 112 ms | 159, 251 ms | 57 % | 0 |
| 4.5 | 800 tokens, 8 s | 109 ms | 251, 375 ms | 71 % | 0 |
| 7.0 | 800 tokens, 8 s | 131 ms | 580, 1 151 ms | its limit | 68 of 210, `agent_busy` |
| 5.0, 450 turns | 300 tokens, 3 s | 98 ms | 162, 254 ms | 74 % | 0 |
| 7.0 | 300 tokens, 3 s | 102 ms | 943, 1 413 ms | its limit | 6 of 140 |
| 9.0 | 300 tokens, 3 s | 101 ms | 1 107, 1 688 ms | its limit | 34 of 180 |

¹ With the pickup from the queue, 77 ms on average. The share of the core is a mean over the whole step,
its slow start and end included.

- **The first bottleneck is the worker's one core.** A turn costs it 0.16 s with a short answer and 0.2 s
  with a long one, so one worker holds the target up to 5 turns a second and loses it before 7. 100 000
  DAU need 6 workers, 8 with the reserve. The architecture said 8 turns a second for one worker; it is
  corrected.
- **Next:** the API, 0.08–0.13 s of its core a turn, a third of a process at 10 000 DAU.
- **Far from their limits:** the database, 15 to 21 transactions a turn with the stand's own background work;
  Valkey, 410 to 670 short commands a turn, most of them the text written ten times a second, and 8 to
  14 KB a turn for ten minutes.
- **Memory:** a worker grows to 410 MB and stays there through the last 350 turns of a run; the API stays
  at 390 MB. No leak; 100 MB are left to the limit.
- **Against the version before the package**, the same turn without a tool at 5 a second: 99 ms of the
  worker's core against 94, platform's time at p95 146 ms against 134; at 7 a second 247 ms against 351.
  The engine did not get heavier.

**The comparison with stage 0**, the same suites on clean exports of `79d56bea` and `17862f96`:

- `gorbusha agent eval --scripted`: 455 turns, no failure on either. 436 turns are the same to the tool, the
  round and the end; 19 reach their answer one round sooner, without `analytics.guide`. 174 turns stop at a
  card on both.
- The safety and Action Gateway suites (`eval/test_*`, `test_action*`, autonomy, egress cards, injection
  watch, routing, turn frame, voice approval, proposal port, person's words, context rules):
  146 tests pass before, the same 146 after.

**Not measured:** English and the 16 languages live, turns without a tool, a continued answer and the
4 000-token summary limit with the real model, another model. They need the provider's budget.

**Released** on 2026-12-23 at 14:18 UTC as `85ca1fba`, the backend alone, without a migration. 97 health
checks over the rollout, one every two seconds, all answered 200; no role restarted and none logged an
error in its first minutes. While all the roles started at once, the scheduler could not queue five ticks
in its first minute; the next ones went through. No live turn was run in production: it holds people's data.
