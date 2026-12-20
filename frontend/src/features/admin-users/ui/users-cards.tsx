"use client";

import { Badge } from "@/components/ui/badge";
import { Link } from "@/lib/navigation";

import type { AccountAction, AdminUser } from "../domain/contract";
import { type DisplayZone, formatDate, formatDateTime } from "../domain/format";
import { ACCOUNT_STATUS_LABEL } from "../domain/labels";
import { AccountKindBadge } from "./account-kind-badge";
import { StateBadge } from "./state-badge";
import { UserRowActionsMenu } from "./user-row-menu";

const cardHref = (user: AdminUser) => `/admin/users/${user.id}`;

/** Список пользователей карточками: на телефоне таблица из шести колонок не помещается. */
export function UsersCards({
  users,
  shown,
  onEdit,
  onAct,
  onDelete,
}: {
  users: AdminUser[];
  shown: DisplayZone;
  onEdit: (user: AdminUser) => void;
  onAct: (user: AdminUser, action: AccountAction) => void;
  onDelete: (user: AdminUser) => void;
}) {
  return (
    <ul className="flex flex-col gap-2">
      {users.map((user) => (
        <li key={user.id} className="rounded-xl border bg-card p-3">
          <div className="flex items-start gap-2">
            <Link
              href={cardHref(user)}
              className="min-w-0 flex-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              <span className="block truncate font-medium hover:underline">
                {user.full_name || user.display_name || user.email}
              </span>
              <span className="block truncate text-muted-foreground text-xs">{user.email}</span>
              <span className="mt-2 flex flex-wrap items-center gap-1.5">
                <AccountKindBadge kind={user.account_kind} />
                {user.account_status ? (
                  <Badge variant="outline">Аккаунт: {ACCOUNT_STATUS_LABEL[user.account_status]}</Badge>
                ) : (
                  <StateBadge state={user.state} />
                )}
              </span>
              <span className="mt-2 block text-sm">
                {user.company ?? "—"}
                {user.city ? <span className="text-muted-foreground"> · {user.city}</span> : null}
              </span>
              <span className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 border-t pt-2 text-xs">
                <span className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground">Создан</span>
                  <span className="tabular-nums">{formatDate(user.created_at, shown)}</span>
                </span>
                <span className="flex flex-col gap-0.5">
                  <span className="text-muted-foreground">Последний вход</span>
                  <span className="tabular-nums">
                    {user.last_login_at ? formatDateTime(user.last_login_at, shown) : "ещё не входил"}
                  </span>
                </span>
              </span>
            </Link>
            <UserRowActionsMenu user={user} onEdit={onEdit} onAct={onAct} onDelete={onDelete} />
          </div>
        </li>
      ))}
    </ul>
  );
}
