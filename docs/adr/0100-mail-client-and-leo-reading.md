# ADR 0100 — Mail client: live mailbox, safe rendering, drafts with files, Leo's reading

- **Status:** accepted by the owner on 2026-12-15 (the release of the mail upgrade was ordered
  in the session that built it).
- **Context documents:** [ARCHITECTURE.md](../design/ARCHITECTURE.md) §6, §9, §11;
  [Leo architecture](../design/leo/ARCHITECTURE.md) §6.3;
  [Mail on Timeweb](../gorbusha/17-MAIL.md);
  [Mail upgrade: audit and plan](../gorbusha/21-MAIL-UPGRADE.md).

## Context

The owner asked for the account's mailbox to reach the level of Gmail or Outlook: attachments
that work, mail that arrives without a reload, HTML mail rendered faithfully and safely, a real
editor with drafts, labels and folders, search, and Leo reading the mail by meaning. The audit
([21-MAIL-UPGRADE](../gorbusha/21-MAIL-UPGRADE.md) §1) found that every request opened a fresh
IMAP session over the whole folder, nothing was kept in the database, the provider password was
not repaired after it drifted (every sync in production failed with `AUTHENTICATIONFAILED`),
attachments were uploaded but never sent, and Leo's "reading" was keyword rules.

## Decision

1. **The database mirrors the mailbox; IMAP is the source of truth.** Folders, messages, flags
   and parsed bodies are stored per account (RLS by `org_id`). A sync reads only new UIDs past
   the folder's cursor, re-reads flags in a window, and resets the folder when `UIDVALIDITY`
   changes. Bodies are fetched with `BODY.PEEK[]`, so reading on the platform never marks mail
   seen behind the person's back. Reads, lists, counts and search are served from PostgreSQL.
2. **Live updates: an IMAP IDLE watcher and Server-Sent Events.** A `QueueCompanion` beside the
   default workers holds IDLE for up to `MAIL_WATCH_CAPACITY` mailboxes, each under a Valkey
   lease (`mail.watch.{org}`), and falls back to periodic sync (2 minutes while the mailbox is
   open, 10 otherwise). A sync publishes on Valkey; `GET /v1/mail/events` streams it to the
   cabinet, which refreshes the list and counts. No browser polling, no duplicate rows: a
   sync is serialised by the lock `mail.sync.{org}` and messages are unique per folder and UID.
3. **One repair of the provider password.** On `AUTHENTICATIONFAILED` the gate sets a new
   password through the Timeweb API under a lock, once, and retries; a second failure is an
   explicit `mailbox_auth_failed` error, never a silent empty inbox. A mailbox the provider no
   longer has is `mailbox_missing`, and a name Timeweb refuses to create while no mailbox holds
   it is `mailbox_name_unavailable`; every refusal is logged with Timeweb's status, code and
   message. The cabinet explains every failure in words and offers
   "Create the mailbox again" (`POST /v1/mail/mailbox/retry`), which creates it anew at the
   same address.
4. **HTML is sanitised on the server and shown in a sandbox.** `nh3` (ammonia) keeps formatting,
   tables, quotes and inline `cid:` pictures and drops scripts, handlers, forms and unsafe
   styles; the cabinet renders the result in an `<iframe sandbox>` without `allow-scripts` and
   with a CSP that blocks remote loads. Remote pictures (and so trackers) load only after the
   person allows them for that message.
5. **Drafts are server records with versions; files are uploads of a new purpose.**
   `mail_drafts` autosave with an optimistic version; files are `uploads` of purpose
   `mail_attachment` (20 MiB per message), copied server-side into the draft. Sending composes
   MIME with every file and inline picture, sends through SMTP under a lock, appends the copy to
   the Sent folder and sets `\Answered` on the original. Drafts are the person's data: exported
   and erased with the account (`mail` handler of the account-data registry).
6. **Labels are the platform's, folders are IMAP's.** Labels live in `mail_labels` and do not
   touch the mailbox; folders are created, renamed and deleted over IMAP and nest by the
   server's hierarchy separator, read from `LIST` (a folder keeps its full path as `name`, its
   parent and the separator). A folder's icon and colour are the platform's own columns and
   never reach the server. A folder moves under another of the person's folders or to the top
   by one IMAP `RENAME`, its subfolders with it; never into itself. A folder with subfolders is
   not deleted.
7. **Leo reads each new message with the Leo model and a structured answer — amending Leo
   architecture §6.3.** The decision point `mail.triage` was planned on Jev (`choice`
   needs_you · fyi · low). Jev returns a label, not the reasons, the action, the deadline and
   the consequences that "Waiting for you" must show. The reading is therefore one call of the
   Leo model with a strict JSON schema, the message wrapped as untrusted content with a random
   boundary, under the person's cross-border consent and a daily budget (400 model reads per
   account); without consent or budget, or when the model fails, language-independent rules
   (headers, bulk markers, addressing) decide. The person's feedback (done, snooze, dismiss,
   "not important from this sender") is stored per sender and fed into later readings.
8. **Leo never sends mail.** Replies in the person's style (eight modes), rewrites of selected
   text and thread and attachment analysis all end in the composer or on screen; sending is
   always the person's click. Questions over the mailbox belong to Leo's own chat, which reads
   mail through the slice's agent tools; Mail has no second question box (owner, 2026-12-15).
9. **One screen, side panels.** The list takes the whole width and an opened conversation
   replaces it (the list stays mounted, hidden, so its scroll and pages survive). Calendar and
   Contacts open a panel on the right: the day of the platform's calendar, read through its
   HTTP API (`/v1/calendar/events`), and the account's correspondents, aggregated from the
   stored mail (`GET /v1/mail/contacts`: senders of received mail and recipients of sent mail,
   spam, drafts and trash aside, the account's own address excluded).
10. **Reads across every company run under the sweep role.** The watcher's scan of ready
   mailboxes and the sweep of stalled readings read `mailboxes` and `mail_readings` under the
   sweep role, granted `SELECT` on both.

## Consequences

- One IMAP connection per open mailbox on the watcher; capacity is a setting, and above it
  mailboxes fall back to periodic sync without losing mail.
- The cabinet needs `proxy_buffering off` and a long read timeout on `/v1/mail/events`.
- A mail-specific Leo read costs a model call per new message, capped per account per day.
- Not done in this package: several mailboxes per account, a Leo agent tool for "Waiting for you", and the cabinet's translations beyond
  English and Russian (the owner's decision: Russian only for now).
