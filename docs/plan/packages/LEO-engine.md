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
