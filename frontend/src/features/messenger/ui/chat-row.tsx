import { memo } from "react";

import { cn } from "cn";
import { Lock, Pin, Trash2 } from "lucide-react";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";

import type { Chat } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { ChatAvatar } from "./chat-avatar";
import { ChatPreview } from "./chat-preview";
import { listTime } from "./format";

const MOST_SHOWN = 99;

function ChatBadges({ chat }: { chat: Chat }) {
  return (
    <span className="flex shrink-0 items-center gap-1">
      {chat.blocked ? <Lock className="size-3.5 text-muted-foreground" role="img" aria-label="Заблокирован" /> : null}
      {chat.unread > 0 ? (
        <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-primary px-1.5 font-medium text-[11px] text-primary-foreground tabular-nums">
          <span className="sr-only">Непрочитанных: </span>
          {chat.unread > MOST_SHOWN ? `${MOST_SHOWN}+` : chat.unread}
        </span>
      ) : null}
    </span>
  );
}

/** One conversation of the list, with its right-click or long-press menu. */
export const ChatRow = memo(function ChatRow({
  chat,
  active,
  onSelect,
  onDelete,
}: {
  chat: Chat;
  active: boolean;
  onSelect: (id: string) => void;
  onDelete: (chat: Chat) => void;
}) {
  const togglePin = useMessengerStore((state) => state.togglePin);
  const toggleBlock = useMessengerStore((state) => state.toggleBlock);
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <button
          type="button"
          onClick={() => onSelect(chat.id)}
          aria-current={active ? "true" : undefined}
          className={cn(
            "flex w-full items-center gap-3 rounded-xl px-2.5 py-2.5 text-start transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            active ? "bg-muted" : "hover:bg-muted/60",
          )}
        >
          <ChatAvatar name={chat.name} online={chat.online && !chat.blocked} src={chat.avatarUrl} />
          <span className="min-w-0 flex-1">
            <span className="flex items-baseline justify-between gap-2">
              <span className="truncate font-medium text-sm">{chat.name}</span>
              <span className="flex shrink-0 items-center gap-1 text-muted-foreground text-xs tabular-nums">
                {chat.pinned ? <Pin className="size-3.5" role="img" aria-label="Закреплён" /> : null}
                {chat.lastMessage ? listTime(chat.lastMessage.at) : null}
              </span>
            </span>
            <span className="mt-0.5 flex min-h-5 items-center justify-between gap-2">
              <ChatPreview chat={chat} active={active} />
              <ChatBadges chat={chat} />
            </span>
          </span>
        </button>
      </ContextMenuTrigger>
      <ContextMenuContent className="w-52">
        <ContextMenuItem onSelect={() => togglePin(chat.id)}>
          <Pin />
          {chat.pinned ? "Открепить" : "Закрепить"}
        </ContextMenuItem>
        <ContextMenuItem onSelect={() => toggleBlock(chat.id)}>
          <Lock />
          {chat.blocked ? "Разблокировать" : "Заблокировать"}
        </ContextMenuItem>
        <ContextMenuSeparator />
        <ContextMenuItem variant="destructive" onSelect={() => onDelete(chat)}>
          <Trash2 />
          Удалить чат
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
});
