# messenger

The supplier's and the store's one messenger (G4.6). It is API-backed: `api/messaging-api.ts`
calls `/v1/conversations*` and `/v1/ws/tickets`; `model/store.ts` is the Zustand state;
`model/socket.ts` is the `/v1/ws/messaging` client; `model/wire.ts` maps API and socket rows
to the existing bubbles; `model/actions.ts`, `send.ts` and `message-actions.ts` own loading,
optimistic sends, edits, deletes, reactions, pins, blocks and forwarding.

The UI (`ui/`) is the unchanged messenger surface: chat list, header, pinned bar, message
bubbles, context menu, composer with uploads, recording, location, emoji, edit/forward
dialogs and the media viewer. The store's `/store/messages` route renders the same screen;
there is no second store or demo list.
