# ADR 0117 — Leo's turn knows when it is done and never waits for what will not come

- **Status:** accepted on 2026-12-23 within the owner's order for
  [the engine package](../plan/packages/LEO-engine.md), which holds every measurement.
- **Amends:** [ADR 0106](0106-leo-execution-architecture.md) (what counts as progress, and when a turn
  that makes none stops), [ADR 0071](0071-leo-memory-slice.md) MM-D6 (when recall searches), and §4.3 of
  the [target architecture](../design/ARCHITECTURE.md) (a silent model). No limit of
  [ADR 0104](0104-leo-no-artificial-work-limits.md) returns.

## Context

Measured on 47 trade questions over the real engine and on production's own metrics:

- 5 turns of 47 took 15 to 51 rounds; production had turns of up to 212. The answer was in the context
  by the fourth round, but from the fifth the server's note told the model to "continue with the next
  necessary steps … do not stop halfway".
- The stall monitor recognised a read by its arguments, so the same empty result under other words
  counted as news and reset it. When it did stop a turn, the note to answer now stood beside the note to
  go on.
- Memory's recall never once finished. The provider embeds a question in 0.43–0.78 s (p50 0.48) and the
  deadline was 0.35 s, so every turn waited a third of a second for nothing. The mark that spares a
  person without facts this wait was written only after a successful recall, so it never was.
- A model that accepts a call and stays silent held the person for 45 s, and then the turn failed: the
  route's next model was never asked.

## Decision

1. **From the third round the model weighs what it has.** The note asks it to compare the context with
   the request: answer if that is enough, an empty result being an answer too; otherwise take everything
   missing in one round, and carry a change through to its end in batches. It is not sent once the task
   is verified complete or the tools are withheld.
2. **Progress is new data, not a new call.** A read is known by the content of its result; SQL rows count
   in any order and without the time the database took. Loading a toolset is preparation, not progress.
   After 3 rounds without anything new the model is told to change its approach; after 6 the tools are
   withheld and it answers honestly. This judges progress and counts no calls, pages or rounds.
3. **A small memory is given whole.** Up to 12 facts and 600 tokens, all confirmed by the person, reach the
   turn at once with no call to the provider. A larger memory, or one with a fact the person did not
   confirm, is searched by the question's vector within 800 ms. An unconfirmed fact taints a run, so it
   still has to be about the question to enter one.
4. **A silent model gives way.** When a person waits, the model was told not to reason and the route has
   another model, the first piece must come within 12 s: 5 times the measured p99 of 776 rounds and above
   the longest of them (7.2 s). The last model of a route is still waited for 45 s.
5. **An earlier message reads the same on every turn.** Attachments in a thread's history are wrapped
   under the boundary keyed to their text, as the summary and the memory already are, so the provider's
   prefix cache keeps them.

## Rejected

- `tool_choice: none` instead of withholding the tools: on 21 replayed rounds both answered every time.
  The empty answers seen before came from the contradictory notes.
- A higher temperature or light reasoning against loops: neither ended one without the note.
- Starting recall at admission and handing it to the worker through Valkey: it saves the queue's pickup
  only for people with a large memory, and adds a second process to the path.

## Consequences

- The boundary of a wrapped attachment no longer changes from turn to turn. Its author still cannot know
  it without the server's key, and the text cannot hold a marker at all: every `<<` in it is broken.
- A tool whose output carries a value that changes by itself looks like progress on every call; such a
  tool names its data with `progress_key`.
