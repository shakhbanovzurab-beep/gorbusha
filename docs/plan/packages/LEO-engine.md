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
