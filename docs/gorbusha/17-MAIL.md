# Mail on Timeweb

**Goal:** every supplier or store account gets a mailbox on the platform's domain at the
moment the account is created, already connected to IMAP and SMTP. The owner never types
mail-server credentials.

## Where it lives

The cabinet's full mailbox is `/app/inbox` and `/store/inbox`: the restored original
three-panel screen with the standalone layout and `MailPreview` iframe at `/app/mail`.
Its data layer is the new IMAP API, not the old demo store.

## Configuration

```env
TIMEWEB_TOKEN=...
TIMEWEB_MAIL_DOMAIN=x-trajectory.ru
```

The optional defaults are `TIMEWEB_API_URL=https://timeweb.cloud`,
`TIMEWEB_IMAP_HOST=imap.timeweb.ru`, `TIMEWEB_IMAP_PORT=993`,
`TIMEWEB_SMTP_HOST=smtp.timeweb.ru`, `TIMEWEB_SMTP_PORT=465`. The token and domain are
configured together or not at all.

Timeweb's `/api/v2/mail` manages **mailboxes** (create, read, change, delete). It has no
message endpoints: incoming mail is read over IMAP, outgoing mail is sent over SMTP.

## Account creation

`POST /v1/accounts` with `{kind: "supplier"|"store", name, seats}` creates the organization,
its owner membership and, after the transaction commits, asks mail to provision a mailbox:

- local part from the account slug (`acme`), a reserved name gets `account-…`;
- a generated 24-character password, encrypted with the `FERNET_KEY` ring;
- `POST /api/v2/mail/domains/{domain}`; a `409` adopts the existing mailbox by setting the
  platform password;
- the password is proven by logging into IMAP and SMTP;
- the row is `ready` with the address, or `failed` with a retryable code.

A provider failure does not fail the account. `GET /v1/mail/mailbox` shows the address and
status; `POST /v1/mail/mailbox/retry` asks Timeweb again. A row is never returned with its
password.

## SMTP from the host

IMAP 993 works from the development workstation. SMTP 465/587 is reachable by TCP but
closes the TLS handshake there; a deployment host must allow outbound submission. The
provisioner records `smtp_unreachable` and leaves the mailbox retryable when it does not.

## Leo in the inbox

`GET /v1/mail/insights?folder_id=` triages the folder (waiting, priority, next step, reply
date) and `GET /v1/mail/messages/{id}/insight` returns the full card: summary, key points,
next step, labels and a reply draft. The cabinet shows a "Needs you" tab and tags, and the
reader's Leo card opens Compose with the draft. The reading is deterministic over the
message text for now; the contract can take the agent's model later.

## Seams

- The mailbox belongs to the account; every member with the cabinet right sees its address
  and status, never the password.
- Deleting the organization cascades its mailbox row; the provider mailbox is disabled by a
  later lifecycle step rather than deleted in the same request.
- The cabinet's Mail section reads folders and messages from IMAP, searches them, opens
  sandboxed HTML, downloads attachments, marks seen/starred and sends through SMTP; reply
  prefills the original. The screen syncs on open and on refresh.
- Compose can attach File Manager files; incoming attachments are stored and downloadable.
  Drafts and an explicit archive/move action are the remaining mail work.
