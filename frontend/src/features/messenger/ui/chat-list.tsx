import { useState } from "react";

import { cn } from "cn";
import { Lock, Pin, Search, Trash2 } from "lucide-react";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";
import { Input } from "@/components/ui/input";
import { matchesSearch, searchScore } from "@/lib/search/match";

import type { Chat } from "../domain/types";
import { ChatAvatar } from "./chat-avatar";
import { ChatPreview } from "./chat-preview";
import { lastMessageOf, listTime, previewOf } from "./format";

/** Conversations sorted by pin and the latest message, with search, counters and a right-click menu. */
export function ChatList({
  chats,
  activeId,
  query,
  onQueryChange,
  onSelect,
  onPin,
  onBlock,
  onDelete,
}: {
  chats: Chat[];
  activeId: string;
  query: string;
  onQueryChange: (value: string) => void;
  onSelect: (id: string) => void;
  onPin: (id: string) => void;
  onBlock: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const [deleting, setDeleting] = useState<Chat | null>(null);
  const term = query.trim();
  const fieldsOf = (chat: Chat) => [chat.name, previewOf(lastMessageOf(chat))];
  const visible = chats
    .filter((chat) => !term || matchesSearch(term, fieldsOf(chat)))
    .sort((left, right) => {
      if (term) {
        const rank = searchScore(term, fieldsOf(right)) - searchScore(term, fieldsOf(left));
        if (rank !== 0) return rank;
      }
      if (left.pinned !== right.pinned) return left.pinned ? -1 : 1;
      const leftAt = lastMessageOf(left)?.at ?? 0;
      const rightAt = lastMessageOf(right)?.at ?? 0;
      return rightAt - leftAt;
    });

  return (
    <>
      <div className="flex h-16 shrink-0 items-center border-b px-3">
        <div className="relative w-full">
          <Search
            className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
            placeholder="Поиск"
            aria-label="Поиск по чатам"
            autoComplete="off"
            className="h-10 rounded-full border-transparent bg-muted ps-8 focus-visible:bg-background"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-2">
        {visible.length === 0 ? (
          <p className="px-3 py-8 text-center text-muted-foreground text-sm">Чаты не найдены</p>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {visible.map((chat) => {
              const last = lastMessageOf(chat);
              return (
                <li key={chat.id}>
                  <ContextMenu>
                    <ContextMenuTrigger asChild>
                      <button
                        type="button"
                        onClick={() => onSelect(chat.id)}
                        className={cn(
                          "flex w-full items-center gap-3 rounded-xl px-2.5 py-2.5 text-start transition-colors",
                          chat.id === activeId ? "bg-muted" : "hover:bg-muted/60",
                        )}
                      >
                        <ChatAvatar name={chat.name} online={chat.online && !chat.blocked} src={chat.avatarUrl} />
                        <span className="min-w-0 flex-1">
                          <span className="flex items-baseline justify-between gap-2">
                            <span className="truncate font-medium text-sm">{chat.name}</span>
                            <span className="flex shrink-0 items-center gap-1 text-muted-foreground text-xs">
                              {chat.pinned ? <Pin className="size-3.5" aria-label="Закреплён" /> : null}
                              {last ? <span>{listTime(last.at)}</span> : null}
                            </span>
                          </span>
                          <span className="mt-0.5 flex items-center justify-between gap-2">
                            <ChatPreview chatId={chat.id} text={previewOf(last)} />
                            <span className="flex shrink-0 items-center gap-1">
                              {chat.blocked ? (
                                <Lock className="size-3.5 text-muted-foreground" aria-label="Заблокирован" />
                              ) : null}
                              {chat.unread > 0 ? (
                                <span className="flex size-5 items-center justify-center rounded-full bg-primary font-medium text-[11px] text-primary-foreground tabular-nums">
                                  {chat.unread}
                                </span>
                              ) : null}
                            </span>
                          </span>
                        </span>
                      </button>
                    </ContextMenuTrigger>
                    <ContextMenuContent className="w-52">
                      <ContextMenuItem onSelect={() => onPin(chat.id)}>
                        <Pin />
                        {chat.pinned ? "Открепить" : "Закрепить"}
                      </ContextMenuItem>
                      <ContextMenuItem onSelect={() => onBlock(chat.id)}>
                        <Lock />
                        {chat.blocked ? "Разблокировать" : "Заблокировать"}
                      </ContextMenuItem>
                      <ContextMenuSeparator />
                      <ContextMenuItem variant="destructive" onSelect={() => setDeleting(chat)}>
                        <Trash2 />
                        Удалить чат
                      </ContextMenuItem>
                    </ContextMenuContent>
                  </ContextMenu>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <AlertDialog open={deleting !== null} onOpenChange={(open) => (open ? undefined : setDeleting(null))}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить чат?</AlertDialogTitle>
            <AlertDialogDescription>Переписка с «{deleting?.name}» будет скрыта из списка.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => {
                if (deleting) onDelete(deleting.id);
                setDeleting(null);
              }}
            >
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
