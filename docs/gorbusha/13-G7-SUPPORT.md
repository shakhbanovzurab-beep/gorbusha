# G7 — Support

**Goal:** a supplier or a store asks for help in the cabinet, and the operator answers every
account from one inbox. One ticket store serves both views.

**Depends on:** G0. **Blocks:** nothing; notifications stay an additive package.

## Delivered

1. **Domain and tables.** The new `support` slice owns `support_tickets`, `support_messages`,
   `support_attachments` and the EU-only, migration-seeded `support_canned_replies`.
   A ticket carries the account, the person who opened it, the account name/e-mail/plan
   snapshots, number from a per-home sequence, subject, category, status, rating, priority,
   assignee, user and operator unread markers and a last-message preview. Messages carry an
   author (`you|support|system`), kind (`reply|note`), optional event
   (`acknowledged|resolved|reopened|assigned`) and body.
2. **Isolation and operator access.** Account rows carry company isolation on `account_id`;
   a foreign account sees and writes nothing (tested). The operator session sets
   `app.operator = on` in its transaction, and a second policy `support_operator_access`
   admits every row for reads and writes. The migration creates `app_operator()`; only the
   admin route opens such a transaction.
3. **User API.** `GET/POST /v1/support/tickets`, `GET /v1/support/tickets/{id}`,
   `POST /v1/support/tickets/{id}/messages`, `PATCH /v1/support/tickets/{id}`. Multipart
   create/reply with up to 5 files of 10 MB; files go to the home's bucket under
   `support/{account}/{ticket}/` and come back as 15-minute presigned links. Opening a
   ticket marks it read; a reply reopens a resolved ticket; resolving/reopening writes a
   system message; rating is accepted once after resolution; unread can be toggled.
4. **Acknowledgement and replies.** The create path writes the
   `acknowledged` system message, the ticket number and the `support.acknowledged` mail;
   an operator reply writes the `support.replied` mail, marks the person's ticket unread and
   emits `support.ticket.replied`. Both mails are queued in the same transaction as the
   message, so the core relay sends once. Templates cover the 16 platform languages with
   Russian and English texts; other languages currently use the English text.
5. **Operator API.** `GET /v1/admin/support/conversations` with status/assignee/priority/
   search, `GET/PATCH /v1/admin/support/conversations/{id}`, `POST .../messages` with
   `internal`, and `GET /v1/admin/support/canned-replies`, all behind the admin session.
   The list merges both homes, maps `awaiting_you` to the panel's `pending`, returns per-tab
   counts and the synthetic operator teammate. Internal notes stay out of the user thread
   (tested); opening a conversation resets the operator's unread count; the user's earlier
   tickets are in the detail.
6. **Frontend switch.** `features/support` and `features/admin-support` call
   `/v1/support/*` and `/v1/admin/support/*`; every mock handler and seed is deleted. The
   support screen sends `X-Portal-Role` from the panel path, keeps its optimistic outbox for
   operator replies and now sends real files as multipart. The messenger's chat list has a
   **Platform support** entry that opens the same support screen for the current panel.
7. **Contracts.** OpenAPI, the generated client and the public-route snapshot were
   regenerated; the support schemas have unique names.

## Verified

- Backend: table existence and company isolation; foreign account cannot read or write;
  the operator flag reads a foreign account's ticket; create → acknowledgement → operator
  reply → user read → folder file URL; internal note invisible to the user and visible to
  the operator; resolve, rate once, second rating refused; reply reopens; canned replies
  seeded; operator list counts and user profile snapshot.
- Real local API: store created ticket #1 with a text attachment through multipart, received
  a presigned download URL, replied, resolved; `/v1/admin/support/conversations` refuses
  without the admin cookie (`401 admin_sign_in_required`).
- Frontend: 554 tests, typecheck, build, React Doctor **100**; no support mocks remain.
- Backend gates: Python Doctor **100**, mypy strict, Ruff, import-linter 9/9.

## Deferred by design

- Push for support replies: the operator inbox polls every 5 s and the user list refreshes on
  open; an SSE/WebSocket channel is additive.
- Mail texts for languages other than Russian and English use the English template until
  translations land.
- The messenger entry opens the support screen; the support thread is the single store, so
  the messenger does not duplicate messages into a second chat row. A true mirrored chat
  conversation is a later UI decision.
- Telegram support notifications reuse G5's connection when notifications are scoped.
