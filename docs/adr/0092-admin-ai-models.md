# ADR 0092 — Admin AI models: Leo catalogue, Studio transcription and expenses

- **Status:** accepted by the owner on 2026-12-10.
- **Context:** [admin dashboard metrics](../admin-dashboard-metrics.md), ADR 0074 (studio models).

## Decision

1. **Models live in the Leo tab.** The catalogue, its prices and the add-model action sit
   beside Leo's model selectors, not on the expenses screen. Adding a model always uses
   OpenRouter; the dialog can immediately assign it as Leo's primary, Leo's fallback or
   Studio's meeting-transcription model.
2. **Only two roles have selectors.** Leo's primary/fallback pair and the platform-wide
   meeting-transcription model are visible. The defaults table for the other Studio roles is
   removed from the cabinet; no product surface edits them.
3. **There is one expenses tab.** It shows the OpenRouter connection, the fresh balance,
   spend KPIs, the daily chart and the top models. The operator can connect a token there.
4. **The token is stored encrypted in the EU platform home.** The API checks it against
   OpenRouter, seals it with the process Fernet ring and reads it on demand; every role picks
   it up within the short cache window without a restart. It never appears in an API answer or
   a log.
5. **The platform-prompt status strip is gone.** The editor keeps saving and publishing, but
   the “Ещё не опубликовано / Черновик ещё не менялся” block is not shown.

## Consequences

- The transcription selector accepts models such as ElevenLabs Scribe that do not read text;
  the transcript role requires only a switched-on standard model.
- A new model is checked by role before assignment: Leo needs text and vision, transcription
  needs no text capability.
- The other Studio roles keep their API defaults for existing Studio clients, but the admin
  cabinet no longer exposes them.
