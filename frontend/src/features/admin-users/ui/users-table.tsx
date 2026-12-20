"use client";

import { type MouseEvent, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useIsMobile } from "@/hooks/use-mobile";
import { Link, useRouter } from "@/lib/navigation";

import type { AccountAction, AdminUser } from "../domain/contract";
import { type DisplayZone, formatDate, formatDateTime } from "../domain/format";
import { ACCOUNT_STATUS_LABEL } from "../domain/labels";
import { useDeleteUser } from "../model/users";
import { AccountActionDialog } from "./account-action-dialog";
import { AccountKindBadge } from "./account-kind-badge";
import { StateBadge } from "./state-badge";
import { UserRowMenu } from "./user-row-menu";
import { UsersCards } from "./users-cards";

const cardHref = (user: AdminUser) => `/admin/users/${user.id}`;

/**
 * The accounts table: who the person is, which side of the platform and when they last signed in. The whole row
 * opens the card; the right button opens the row's menu.
 */
export function UsersTable({ users, shown }: { users: AdminUser[]; shown: DisplayZone }) {
  const router = useRouter();
  const remove = useDeleteUser();
  const mobile = useIsMobile();
  const [acting, setActing] = useState<{ user: AdminUser; action: AccountAction } | null>(null);
  const open = (user: AdminUser) => router.push(cardHref(user));
  // Ссылка с именем ведёт туда же сама: клик по ней строка не повторяет.
  const openRow = (user: AdminUser) => (event: MouseEvent<HTMLTableRowElement>) => {
    if (!(event.target instanceof Element && event.target.closest("a"))) open(user);
  };

  return (
    <div className="overflow-x-auto">
      {mobile ? (
        <UsersCards
          users={users}
          shown={shown}
          onEdit={open}
          onAct={(target, action) => setActing({ user: target, action })}
          onDelete={(target) => remove.mutate(target)}
        />
      ) : (
        <Table className="min-w-[900px]">
          <TableHeader>
            <TableRow>
              <TableHead>Человек</TableHead>
              <TableHead>Тип</TableHead>
              <TableHead>Компания</TableHead>
              <TableHead>Состояние</TableHead>
              <TableHead>Создан</TableHead>
              <TableHead>Последний вход</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {users.map((user) => (
              <UserRowMenu
                key={user.id}
                user={user}
                onEdit={open}
                onAct={(target, action) => setActing({ user: target, action })}
                onDelete={(target) => remove.mutate(target)}
              >
                <TableRow className="cursor-pointer" onClick={openRow(user)}>
                  <TableCell className="max-w-64">
                    <Link href={cardHref(user)} className="block truncate font-medium hover:underline">
                      {user.full_name || user.display_name || user.email}
                    </Link>
                    <span className="block truncate text-muted-foreground text-xs">{user.email}</span>
                  </TableCell>
                  <TableCell>
                    <AccountKindBadge kind={user.account_kind} />
                  </TableCell>
                  <TableCell className="max-w-56">
                    <span className="block truncate">{user.company ?? "—"}</span>
                    {user.city ? <span className="block text-muted-foreground text-xs">{user.city}</span> : null}
                  </TableCell>
                  <TableCell>
                    {user.account_status ? (
                      <Badge variant="outline">Аккаунт: {ACCOUNT_STATUS_LABEL[user.account_status]}</Badge>
                    ) : (
                      <StateBadge state={user.state} />
                    )}
                  </TableCell>
                  <TableCell className="tabular-nums">{formatDate(user.created_at, shown)}</TableCell>
                  <TableCell className="whitespace-nowrap tabular-nums">
                    {user.last_login_at ? formatDateTime(user.last_login_at, shown) : "ещё не входил"}
                  </TableCell>
                </TableRow>
              </UserRowMenu>
            ))}
          </TableBody>
        </Table>
      )}
      {acting ? (
        <AccountActionDialog user={acting.user} action={acting.action} onClose={() => setActing(null)} />
      ) : null}
    </div>
  );
}
