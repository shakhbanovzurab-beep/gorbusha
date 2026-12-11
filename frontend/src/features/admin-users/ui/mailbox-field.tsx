"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { MAILBOX_DOMAIN, mailboxNameProblem } from "../domain/mailbox";

/** Имя почтового ящика аккаунта на домене платформы; пустое — ящик назовут по компании. */
export function MailboxField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const problem = mailboxNameProblem(value);
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor="account-mailbox">Почтовый ящик</Label>
      <div className="flex items-center gap-2">
        <Input
          id="account-mailbox"
          value={value}
          onChange={(event) => onChange(event.target.value.trim().toLowerCase())}
          placeholder="sales"
          maxLength={40}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={problem !== null}
          aria-describedby="account-mailbox-hint"
        />
        <span className="shrink-0 text-muted-foreground text-sm">@{MAILBOX_DOMAIN}</span>
      </div>
      <p id="account-mailbox-hint" className={problem ? "text-destructive text-sm" : "text-muted-foreground text-sm"}>
        {problem ?? "Ящик создаётся в Timeweb и сразу подключается к почте кабинета. Пусто — по названию компании."}
      </p>
    </div>
  );
}
