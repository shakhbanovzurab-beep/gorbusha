# ADR 0122 — Leo's turn survives a broken answer, an outage and a long talk

- **Status:** accepted on 2026-12-23 within the owner's order for
  [the engine package](../plan/packages/LEO-engine.md), which holds every measurement.
- **Amends:** [ADR 0031](0031-leo-context-budget-and-compaction.md) (the thread summary's cap and what is
  folded), [ADR 0103](0103-leo-context-compaction-and-recovery.md) (a round asked again); §7.3, §8.3 and
  §11.1 of the [Leo architecture](../design/leo/ARCHITECTURE.md).

## Context

Each failure below was injected into the code as it stood. A provider or Valkey fails for a second now and
then, and any one of these cost the person the whole turn, or left a wrong record of it.

| Failure | What happened |
|---|---|
| The stream broke in the middle of a sentence or of a tool call | the turn failed, though nothing had been done yet in that round |
| The provider's filter cut the reply | the half was recorded as Leo's answer |
| The model wrote a tool call as text | the markup was recorded as Leo's answer |
| The answer reached the token limit | it stopped mid-word, and the person had to write "continue" |
| Valkey was away for one second while Leo answered | the run failed, and the open stream stayed silent |
| The summary model answered nothing | the old summary was replaced by nothing, its messages gone from the context |
| The summary model reasoned | on production's utility model 34–60 words were left of a summary: about 900 of its 1 000 tokens went to reasoning |
| The person approved or rejected a card long ago | the summary never heard of it |
| The last answer was long | it was folded at once, and "sort them" had nothing to sort |

## Decision

1. **A round has no effect until its calls run, so a broken one is asked again.** A stream that broke
   after its first words, a stalled model and a reply with nothing a person can read get one more attempt
   within what is left of the round's 180 s, when at least 10 s are left. The half already shown is
   withdrawn with `text.replace`. Every attempt has its own effect key, so each is paid and recorded once.
   An error sent inside a stream that has begun keeps its own status.
2. **A refusal is a refusal.** `content_filter` ends the run as `model_refused` with the text withdrawn.
   Nobody asks another model in the hope that it agrees.
3. **An answer cut by the token limit goes on by itself**, in the same message, from the character where it
   stopped. It ends when the model finishes, adds nothing new, repeats itself, or the segment's 120 s are
   over; only then is the message marked `truncated`. This is a judgement of progress, not a count.
4. **A second without Valkey is not the end of a turn.** The run keeps its events, sends them in order when
   the server is back, and after a send it is unsure of asks for the log's last number first: no event is
   lost or doubled. The event that closes the stream waits up to 10 s. If it never arrives, the API gives
   the whole answer and its end from the database.
5. **A long conversation keeps its last exchange and its decisions.**
   - The last question and answer are never folded and always fit the window; the longer of the two is
     shortened when both do not.
   - Old messages are folded in portions of at most 12 000 tokens, each on top of the summary before it,
     so none is skipped.
   - A decided card enters the text to summarise as a line of Gorbusha.
   - The summary is written in the order of its worth: the goal and the limits, what was decided, what was
     done, what is unfinished, other facts; at most 250 words.
   - Its segment is 2 000 tokens instead of 1 000: 250 Russian words after a long first question take
     about 1 500. The model may spend 4 000, because it also reasons.
   - An empty, refused or cut summary changes nothing; the messages wait for the next turn.

## Rejected

- **A higher similarity floor or fewer facts in recall.** Measured on 40 invented facts of a store and 16
  questions: at the floor of 0.55 recall is 0.82 and precision 0.14; at 0.68 precision is 0.38, but recall
  falls to 0.70. The measurement of ADR 0071 in 16 languages shows the same: unrelated facts reach 0.79, needed
  ones start at 0.58. Eight facts instead of twelve kept the recall of this small Russian set; the other
  15 languages were measured at twelve only, and the gain is at most 200 tokens. A missed limit ("no more
  than 30 % in advance") costs more than an unrelated line.
- **Another model after a refusal**, and **a fixed number of continuations** (ADR 0104).
- **Keeping the events of an outage in PostgreSQL.** The answer is already there; the events only show it
  sooner.

## Consequences

- A repeated round is paid twice; it happens only when the first attempt gave nothing to keep.
- The thread's context grows by up to 1 000 tokens in long conversations only.
- When Valkey fails at the very moment a worker picks the run up, the run still ends `failed`: nothing has
  been done, and the person sees an honest message.
