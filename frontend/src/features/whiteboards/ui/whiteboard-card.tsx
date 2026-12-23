"use client";

import { Copy, SquareArrowOutUpRight, Trash2 } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { Button } from "@/components/ui/button";
import { ContextMenu, ContextMenuContent, ContextMenuGroup } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";
import { Link, useRouter } from "@/lib/navigation";

import type { Whiteboard } from "../domain/contract";

/** Доска в списке: открывается нажатием, действия — кнопками под ней и в меню правой кнопки. */
export function WhiteboardCard({
  board,
  href,
  onDuplicate,
  onDelete,
}: {
  board: Whiteboard;
  href: string;
  onDuplicate: () => void;
  onDelete: () => void;
}) {
  const t = useTranslations("whiteboards");
  const common = useTranslations("common");
  const format = useFormatter();
  const router = useRouter();
  const title = board.title || t("untitled");
  const remove = () => {
    if (window.confirm(`${t("delete")}: ${title}`)) onDelete();
  };
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <div className="group relative flex flex-col gap-2 rounded-xl border p-4 hover:bg-muted/30">
          <Link href={href} className="flex min-h-24 flex-col gap-2">
            <span className="line-clamp-2 font-medium">{title}</span>
            <span className="mt-auto text-muted-foreground text-xs">
              {format.dateTime(new Date(board.updated_at), { dateStyle: "medium" })}
            </span>
          </Link>
          <div className="flex gap-1 transition-opacity pointer-fine:opacity-0 pointer-fine:group-focus-within:opacity-100 pointer-fine:group-hover:opacity-100">
            <Button variant="ghost" size="icon-sm" aria-label={t("duplicate")} onClick={onDuplicate}>
              <Copy />
            </Button>
            <Button variant="ghost" size="icon-sm" aria-label={t("delete")} onClick={remove}>
              <Trash2 />
            </Button>
          </div>
        </div>
      </ContextMenuTrigger>
      <ContextMenuContent className="w-52">
        <ContextMenuGroup>
          <ContextMenuItem onSelect={() => router.push(href)}>
            <SquareArrowOutUpRight />
            {common("actions.open")}
          </ContextMenuItem>
          <ContextMenuItem onSelect={onDuplicate}>
            <Copy />
            {t("duplicate")}
          </ContextMenuItem>
        </ContextMenuGroup>
        <ContextMenuSeparator />
        <ContextMenuItem variant="destructive" onSelect={remove}>
          <Trash2 />
          {t("delete")}
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}
