# support

Tickets between a person and Gorbusha's operator: one thread with files, a status and a rating, answered from one inbox.

- Plan: [docs/gorbusha/13-G7-SUPPORT.md](../../../../../docs/gorbusha/13-G7-SUPPORT.md). Leo on the operator's side: [ADR 0098](../../../../../docs/adr/0098-leo-operational-assistant.md) LO-D6.
- Public surface: `contracts` — the events `support.ticket.replied` and `support.ticket.resolved`.

## Tables

`support_tickets`, `support_messages`, `support_attachments`, `support_canned_replies`.

## Rules

- A person reads only the tickets of their own account. The operator works through the admin session and the `app_operator()` transaction flag.
- The acknowledgement and the reply notice are written in the transaction of the message; the core relay sends them.
- Files are checked, kept in the bucket and read by short-lived links.

## Routes

`/v1/support/tickets` for the person: open, list, read, reply, resolve, rate. `/v1/admin/support/conversations` and `/canned-replies` for the operator.
