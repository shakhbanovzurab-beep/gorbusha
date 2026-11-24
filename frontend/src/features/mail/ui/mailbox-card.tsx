"use client";

import { useMailbox } from "../model/use-mail";

export function MailboxCard() {
  const mailbox = useMailbox();
  return (
    <div className="rounded-lg bg-muted/40 px-2.5 py-2">
      <p className="truncate font-medium text-sm" dir="ltr">
        {mailbox.data?.address ?? "—"}
      </p>
      <p className="text-muted-foreground text-xs">
        {mailbox.data?.status === "ready" ? "IMAP · SMTP" : (mailbox.data?.last_error ?? "—")}
      </p>
    </div>
  );
}
