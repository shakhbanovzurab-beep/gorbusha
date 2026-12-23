# complaints

A person's complaint about a supplier or a store, and the operator's queue that settles it: evidence, history, decision and sanctions in one place.

- Leo on the operator's side: [ADR 0098](../../../../../docs/adr/0098-leo-operational-assistant.md) LO-D6.
- Public surface: none. Other slices do not depend on this one.

## Tables

`complaints`, `complaint_attachments`, `complaint_events` (the processing history both sides read).

## Rules

- Evidence files are checked before they are stored, kept in the bucket and read by short-lived links. A complaint that fails to save leaves no files behind.
- Every step writes its event and its letter in the transaction that changes the complaint.

## Routes

`POST /v1/complaints` (rate-limited), `GET /v1/complaints` and `/{id}` for the person; `/v1/admin/complaints` for the operator: the queue, one complaint, its status, a message and a sanction.
