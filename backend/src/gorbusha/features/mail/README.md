# mail

The account's own mailbox inside the cabinet: reading, drafts, sending, labels and folders, with Leo reading what arrives and naming the letters that wait for the person.

- Plan: [docs/gorbusha/17-MAIL.md](../../../../../docs/gorbusha/17-MAIL.md) and [21-MAIL-UPGRADE.md](../../../../../docs/gorbusha/21-MAIL-UPGRADE.md). Decision: [ADR 0100](../../../../../docs/adr/0100-mail-client-and-leo-reading.md).
- Provides `MAILBOX_PROVISIONER` (workspaces' port: a new account gets its mailbox) and `ACCOUNT_DATA_HANDLERS` (a person's drafts, for export and erasure).

## Tables

`mailboxes`; the mirror of the server: `mail_folders`, `mail_messages`, `mail_attachments`; the client's own rows: `mail_labels`, `mail_message_labels`, `mail_drafts`, `mail_draft_attachments`; Leo's: `mail_readings`, `mail_sender_feedback`, `mail_style_profiles`.

## How mail arrives

The IMAP server is the source of truth, the tables are its mirror. The watcher beside the `default` workers holds IMAP IDLE for each mailbox and asks for a sync pass; `POST /v1/mail/sync` asks for the same pass. Changes reach the open cabinet through `GET /v1/mail/events`.

## Rules

- The mailbox password is stored encrypted; a server's certificate and name are checked before the password goes out.
- Incoming HTML passes an allow-list here and then the cabinet's sandbox.
- Triage without the model uses only signals that do not depend on a language (`domain/triage_rules.py`).

## Routes

`/v1/mail/mailbox`, `/folders`, `/labels`, `/messages`, `/drafts`, `/contacts`, `/waiting`, `/assist/rewrite` and the readings, replies and analyses of a message.

## Leo

`mail.search`, `mail.read` and `mail.folders` read; `mail.send`, `mail.move`, `mail.flag` and `mail.delete` act after the person approves the card.

## Settings

`settings.py`: Timeweb Mail's API and the IMAP and SMTP endpoints. `mail_watch_capacity = 0` switches the watcher off.
