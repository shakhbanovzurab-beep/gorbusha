"use client";

import type { ReactNode } from "react";

import { Pencil, Trash2 } from "lucide-react";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";

/** Right-click menu for a table row: open the record, run its actions or delete it. */
export function RowContextMenu({
  onOpen,
  onDelete,
  deleteLabel,
  actions,
  children,
}: {
  onOpen: () => void;
  onDelete: () => void;
  deleteLabel: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>{children}</ContextMenuTrigger>
      <ContextMenuContent className="w-52">
        <ContextMenuItem onSelect={onOpen}>
          <Pencil />
          Открыть
        </ContextMenuItem>
        {actions}
        <ContextMenuSeparator />
        <ContextMenuItem variant="destructive" onSelect={onDelete}>
          <Trash2 />
          {deleteLabel}
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}
