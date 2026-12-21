# 0110 — Model improvement, approximate location and analytics cookies are on until refused

- **Status:** decided by the owner on 2026-12-21.
- **Context:** Settings › Privacy has three switches that were off until the person turned them on:
  "Help improve the models" (`improve_models`), "Share approximate location" (`share_location`)
  and "Analytics and marketing cookies" (ADR 0047). The owner wants all three on for everyone who
  has not chosen.

## Decision

1. `ConsentJournal.current` reads a kind never recorded as its default: `improve_models` and
   `share_location` (`GRANTED_UNTIL_REFUSED` in `identity/domain/consents.py`) are granted;
   `personal_data`, `cross_border` and `marketing` stay not given. A recorded choice always wins,
   so a person who turned a switch off keeps it off.
2. Turning a default-on switch off writes a journal row and emits `identity.consent.changed`, as
   any change does. No rows are written for the default itself: the journal records only what a
   person did.
3. The cabinet treats a missing `gorbusha_consent` cookie as `granted` (`effectiveConsent`):
   GTM starts with Consent Mode updated to granted, and the switch in Settings › Privacy shows on.
   Turning it off stores `denied` for 180 days, as before.

## Consequences

- Legal risk, accepted by the owner: under the GDPR (the database is in the EU) and the Russian
  152-FZ a pre-ticked or implied consent is not valid consent, and analytics cookies need prior
  consent under the ePrivacy rules. Processing that relies on these defaults may be found to have
  no lawful basis. Revisit before marketing in the EU or on a regulator's request.
- Leo may keep a rated answer as an evaluation case for every person who has not refused.
- Rolling back is code only: restore the `False` default and `null` cookie reading; no data
  migration, because defaults were never written to the journal.
