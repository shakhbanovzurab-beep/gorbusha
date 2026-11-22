import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Link } from "@/lib/navigation";

import type { AdminUser } from "../domain/contract";
import { type DisplayZone, formatDate, formatDateTime } from "../domain/format";
import { ACCOUNT_STATUS_LABEL, homeLabel } from "../domain/labels";
import { AccountKindBadge } from "./account-kind-badge";
import { StateBadge } from "./state-badge";

/** The accounts table: who the person is, which side of the platform and when they last signed in. */
export function UsersTable({ users, shown }: { users: AdminUser[]; shown: DisplayZone }) {
  return (
    <div className="overflow-x-auto">
      <Table className="min-w-[900px]">
        <TableHeader>
          <TableRow>
            <TableHead>Человек</TableHead>
            <TableHead>Тип</TableHead>
            <TableHead>Компания</TableHead>
            <TableHead>Состояние</TableHead>
            <TableHead>Дом данных</TableHead>
            <TableHead>Создан</TableHead>
            <TableHead>Последний вход</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {users.map((user) => (
            <TableRow key={user.id}>
              <TableCell className="max-w-64">
                <Link href={`/admin/users/${user.id}`} className="block truncate font-medium hover:underline">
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
              <TableCell>{homeLabel(user.home)}</TableCell>
              <TableCell className="tabular-nums">{formatDate(user.created_at, shown)}</TableCell>
              <TableCell className="whitespace-nowrap tabular-nums">
                {user.last_login_at ? formatDateTime(user.last_login_at, shown) : "ещё не входил"}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
