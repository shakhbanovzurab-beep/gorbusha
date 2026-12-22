# ADR 0113 — Messenger: deleting for oneself, and a map in the cabinet's own colours

- **Status:** accepted by the owner on 2026-12-22.
- **Builds on:** [ADR 0112](0112-messenger-sync-delivery-and-server-owned-calls.md) (revisions and
  the change feed), [ADR 0099](0099-messenger-at-rest-encryption-and-verified-calls.md).
- **Context documents:** [G4 messaging](../gorbusha/10-G4-MESSAGING.md).

## Context

Only the author could delete a message, always for both sides, and a call's line could not be
deleted at all. The owner asked for Telegram's rule: one's own message goes from one's own view
or from both, the other side's message only from one's own view, and every kind can be deleted.

A location was an `openstreetmap.org` frame: light in the dark theme, with the site's own
buttons and donation link, and only the device's position could be sent.

## Decision

1. **A removal is a mark, not a deletion.** `message_removals` holds one row per message and
   account; the message stays for the other side. Every read for an account (history, changes,
   pins, unread count, list preview, list search, attachments, replies, reactions) leaves out what
   it removed. The mark belongs to the account, like a hidden chat, not to one of its people.
2. **One request for a mixed selection.** `POST .../messages/delete` takes `for_everyone`
   (default `true`, as before): the account's own messages go from both sides, the rest only from
   its view. With `false` everything goes only from its view. "Own" is the account's, so a
   colleague may delete it; editing stays with the author.
3. **A removal is a revision.** The account's other devices learn about it from the socket frame or
   the change feed. The other side gets no frame and nothing in its feed; it sees only that the
   conversation's number grew. An edit or a reaction is published only to the accounts that still
   see the message, so a removed one never comes back.
4. **The map is drawn by the cabinet.** Tiles come from the same source as before,
   `tile.openstreetmap.org`, as pictures; a CSS filter recolours them for each theme. The message
   shows plain tiles with a pin; the picker and the viewer use Leaflet, loaded when opened. The
   place is the device's or any point chosen on the map. "Open in Yandex Maps" is a link: nothing
   goes to Yandex until it is pressed.
5. **The credit stays, off the map.** The data's licence requires naming OpenStreetMap, so one small
   line stands under the open map. The site's buttons, links and donation text are gone.

## Consequences

- The migration only adds a table. The previous release works with it, but shows removed messages
  again if it is rolled back to.
- The tile server is free and has no guaranteed availability; it may refuse a heavy user. The address
  is one constant (`domain/map-tiles.ts`) and one CSP entry, so another source is a small change.
- There is no address search: it needs a geocoding service, which is the owner's choice.
