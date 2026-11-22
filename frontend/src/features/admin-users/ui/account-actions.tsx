"use client";

import { useState } from "react";

import { LockKeyhole, LockKeyholeOpen } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { AccountAction, AdminUserCard } from "../domain/contract";
import { AccountActionDialog } from "./account-action-dialog";

/** What the person's own state stops, before the account status is considered. */
const PERSON_UNAVAILABLE: Partial<Record<AdminUserCard["user"]["state"], string>> = {
  banned: "Аккаунт закрыт навсегда до отказа от бана; разблокировать его нельзя.",
  deletion_scheduled: "Человек попросил удалить аккаунт: пока идёт окно удаления, блокировать нечего.",
  deleting: "Аккаунт удаляется.",
  transferring: "Аккаунт переносится в другой дом данных; действия доступны после переноса.",
  deleted: "Аккаунт удалён.",
};

const ACCOUNT_UNAVAILABLE: Partial<Record<NonNullable<AdminUserCard["user"]["account_status"]>, string>> = {
  pending: "Аккаунт ещё не одобрен оператором.",
  paused: "Аккаунт приостановлен; блокировка доступна после возобновления.",
};

export function AccountActions({ card }: { card: AdminUserCard }) {
  const [opening, setOpening] = useState<AccountAction | null>(null);
  const { state, account_status: status, company_id: accountId } = card.user;
  const reason =
    accountId === undefined
      ? "У человека нет аккаунта: блокировать нечего."
      : (PERSON_UNAVAILABLE[state] ?? (status ? ACCOUNT_UNAVAILABLE[status] : undefined));

  return (
    <div className="flex flex-wrap items-center gap-2">
      {status === "active" && reason === undefined ? (
        <Button variant="outline" size="sm" onClick={() => setOpening("block")}>
          <LockKeyhole aria-hidden="true" />
          Заблокировать
        </Button>
      ) : null}
      {status === "frozen" && reason === undefined ? (
        <Button variant="outline" size="sm" onClick={() => setOpening("unblock")}>
          <LockKeyholeOpen aria-hidden="true" />
          Разблокировать
        </Button>
      ) : null}
      {reason ? <p className="text-muted-foreground text-sm">{reason}</p> : null}
      <AccountActionDialog card={card} action={opening} onClose={() => setOpening(null)} />
    </div>
  );
}
