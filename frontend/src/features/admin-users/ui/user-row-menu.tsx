"use client";

import type { ReactNode } from "react";

import { LockKeyhole, LockKeyholeOpen, MoreVertical, Pencil, Trash2 } from "lucide-react";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { Button } from "@/components/ui/button";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";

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

/** То же меню, но кнопкой: на телефоне и планшете правого клика по строке нет. */
export function UserRowActionsMenu({ user, onEdit, onAct, onDelete }: Omit<UserRowMenuProps, "children">) {
  const action = blockAction(user);
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          className="shrink-0"
          aria-label={`Действия с пользователем ${user.full_name || user.display_name || user.email}`}
        >
          <MoreVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        <DropdownMenuItem onSelect={() => onEdit(user)}>
          <Pencil />
          Редактировать
        </DropdownMenuItem>
        <DropdownMenuItem disabled={action === null} onSelect={() => (action ? onAct(user, action) : undefined)}>
          {action === "unblock" ? <LockKeyholeOpen /> : <LockKeyhole />}
          {action === "unblock" ? "Разблокировать" : "Заблокировать"}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" disabled={GONE.has(user.state)} onSelect={() => onDelete(user)}>
          <Trash2 />
          Удалить
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
