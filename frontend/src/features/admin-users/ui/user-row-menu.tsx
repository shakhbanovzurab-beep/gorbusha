"use client";

import type { ReactNode } from "react";

import { LockKeyhole, LockKeyholeOpen, Pencil, Trash2 } from "lucide-react";

import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";

import type { AccountAction, AdminUser } from "../domain/contract";

// Удалять уже нечего: аккаунт стирается или стёрт.
const GONE: ReadonlySet<AdminUser["state"]> = new Set(["deleting", "deleted"]);

/** Какое действие блокировки доступно строке: только у работающего аккаунта человека без бана и удаления. */
function blockAction(user: AdminUser): AccountAction | null {
  if (user.company_id === undefined || user.state !== "active") return null;
  if (user.account_status === "active") return "block";
  if (user.account_status === "frozen") return "unblock";
  return null;
}

type UserRowMenuProps = {
  user: AdminUser;
  onEdit: (user: AdminUser) => void;
  onAct: (user: AdminUser, action: AccountAction) => void;
  onDelete: (user: AdminUser) => void;
  children: ReactNode;
};

/** Меню строки по правой кнопке: открыть карточку, заблокировать или разблокировать, удалить сразу. */
export function UserRowMenu({ user, onEdit, onAct, onDelete, children }: UserRowMenuProps) {
  const action = blockAction(user);
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>{children}</ContextMenuTrigger>
      <ContextMenuContent className="w-52">
        <ContextMenuItem onSelect={() => onEdit(user)}>
          <Pencil />
          Редактировать
        </ContextMenuItem>
        <ContextMenuItem disabled={action === null} onSelect={() => (action ? onAct(user, action) : undefined)}>
          {action === "unblock" ? <LockKeyholeOpen /> : <LockKeyhole />}
          {action === "unblock" ? "Разблокировать" : "Заблокировать"}
        </ContextMenuItem>
        <ContextMenuSeparator />
        <ContextMenuItem variant="destructive" disabled={GONE.has(user.state)} onSelect={() => onDelete(user)}>
          <Trash2 />
          Удалить
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}
