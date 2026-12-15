# Mail upgrade: audit, causes and plan (2026-12-14)

The owner asked for a full audit of the cabinet's Mail screen and its upgrade to a production
mail client with Leo inside it. This file records what the audit found, why each failure
happened, and what replaced it. The decisions are [ADR 0100](../adr/0100-mail-client-and-leo-reading.md);
the mailbox and its provisioning stay as [17-MAIL.md](17-MAIL.md) describes.

## 1. Audit: what was broken and why

| # | Symptom | Cause found in the code or the logs |
|---|---|---|
| A1 | Attachments never reach the recipient | The composer uploaded files with the messenger's purpose `message_attachment` and then asked Files to register them, which claims only `file_manager` uploads: every registration answered 409, the composer showed a generic error and the message left without files. The quick-reply bar dropped its files the same way. |
| A2 | New mail appears only after a reload | There was no server-side watcher and no push channel. The cabinet synced once, on open. In production every `POST /v1/mail/sync` of the last three days ended in an unhandled 500: IMAP answered `AUTHENTICATIONFAILED` and nothing caught it. |
| A3 | Every message showed as read | The sync fetched `RFC822`, which sets `\Seen` on the server, then read the flags of that same fetch. Reading the mailbox marked it read on every client. |
| A4 | Moving a message broke the folder cursor | The folder's `last_uid` was recomputed as the highest UID of its rows, and a moved row kept its source UID. A message moved from INBOX (UID 500) to Archive (cursor 10) set Archive's cursor to 500 and skipped 11–499; the next sync fetched the moved message again as a duplicate. |
| A5 | Changes made in another client never arrived | Flags and deletions were read only for new UIDs; a message read, flagged or expunged elsewhere kept its old state forever. UIDVALIDITY was stored but never checked. |
| A6 | Russian folder names appeared as `&BB4EQgQ...` | IMAP folder names (modified UTF-7, RFC 3501) were never decoded. The Sent copy went to a hard-coded `Sent`, and its failure was swallowed by `suppress(Exception)`. |
| A7 | HTML mail shown as raw markup | The reader rendered `body_text or body_html` as plain text with `white-space: pre-wrap`; an HTML-only message showed its tags. Inline (`cid:`) images were dropped by the parser. Nothing sanitised the HTML. |
| A8 | Broken emoji | The cabinet's font stacks named no colour-emoji font, so systems without a fallback drew tofu; avatars took `name[0]`, half of a surrogate pair for a name that starts with an emoji; snippets were cut by code point, splitting ZWJ sequences and skin-tone modifiers. |
| A9 | Leo misjudged importance | "Leo's reading" was a regular expression over Russian and English words (`?`, «прошу», `please`, «срочно»): it flagged any question mark, missed every other language (against CLAUDE.md's rule that no logic branches on language), had no context, no sender history and no feedback. The draft was one fixed sentence. |
| A10 | Decorative controls | Pin and Priority lived only in the tab's memory; Leo's corrections were lost on reload; "Priority" duplicated the inbox; several menu items had no server action. |
| A11 | Swallowed errors | `move`, flag writes and the Sent copy wrapped IMAP calls in `suppress(Exception)`: a failed write looked successful. |
| A12 | Debt | `application/mail.py` (594 lines), `channels/agent_tools.py` (329) and `channels/http/messages.py` (301) were in the file-length baseline. |

## 2. Technical limits

- Timeweb's API manages mailboxes only; messages travel over IMAP (993) and SMTP (465). From
  the production host both ports are open since 2026-12-13.
- Timeweb supports IMAP IDLE; one connection per mailbox is the push channel.
- Python 3.14's `imaplib` has `IDLE` (`IMAP4.idle`), so no new IMAP dependency is needed.
- A mailbox belongs to an account, not to a person; its owner (`mailboxes.created_by`) pays
  for Leo's background reading, under that person's cross-border consent.

## 3. What replaced it

1. **Sync engine** — `BODY.PEEK[]` (no side effects), flag and expunge reconciliation per folder,
   UIDVALIDITY reset, modified UTF-7 names, `UID MOVE` with the new UID from `COPYUID`, a
   per-mailbox lock so two syncs never interleave, and explicit error codes
   (`mailbox_auth_failed`, `imap_unavailable`). An authentication failure repairs the platform's
   own password through Timeweb's API once, then marks the mailbox `failed`.
2. **Realtime** — a watcher beside the `default` workers holds one IMAP IDLE connection per
   ready mailbox (a Valkey lease keeps one watcher per mailbox across replicas), syncs on every
   change and publishes `mail.changed` to the account's topic; the cabinet listens on
   `GET /v1/mail/events` (SSE) and refetches only what changed. A reconnect refetches; the sync
   is idempotent by `(folder, uid)`.
3. **Rendering** — the server sanitises HTML with `nh3` (an allow-list, no scripts, no event
   handlers, no forms, no external CSS), resolves `cid:` images to short-lived links and marks
   remote images; the cabinet renders the result in a sandboxed iframe with a CSP and loads
   remote images only when the person allows them.
4. **Composer** — a WYSIWYG editor (Tiptap) with formatting, links, images, emoji and quotes;
   drafts are stored on the server and autosaved; attachments use their own upload purpose
   `mail_attachment`, show progress and can be removed before sending; drag and drop works on
   the whole window.
5. **Leo** — every new incoming message gets a reading from the person's Leo model: triage
   (`needs_you`, `fyi`, `low`), why, the expected action, urgency, the reply-by date, what
   happens if it is ignored, a summary, tasks, dates, amounts and conditions. The context is
   the thread, the sender's history and the person's earlier corrections. "Waiting for you"
   collects the `needs_you` messages; the person can mark one done, snooze it or exclude it,
   and the exclusion teaches the next readings about that sender. Replies are drafted in the
   person's style, built from their sent mail, in eight modes, and always land in the
   composer — Leo never sends mail by itself. Leo also summarises threads, rewrites selected
   text in the editor, analyses attachments and answers questions over the mailbox.
6. **Navigation** — Inbox, Waiting for you, Important, Unread, Sent, Drafts, Archive,
   Attachments, Spam, Trash, Labels and Folders, with counts; labels are the platform's,
   folders are IMAP folders; bulk selection and actions; threads grouped into conversations.
7. **Search** — full-text search across the mailbox with filters (from, to, subject, dates,
   attachments, unread, important, folder, label) and Leo's search by meaning.

## 4. Status

Done and released on 2026-12-15; decisions in [ADR 0100](../adr/0100-mail-client-and-leo-reading.md). Open: several
mailboxes per account, moving a folder under another parent, a Leo tool for "Waiting for you", translations beyond
English and Russian.
