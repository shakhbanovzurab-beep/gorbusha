import { cn } from "cn";

import { ContextMenu, ContextMenuTrigger } from "@/components/ui/context-menu";

import type { Chat, MediaItem, Message } from "../domain/types";
import type { MessageActions } from "./message-actions";
import { MessageBubble } from "./message-bubble";
import { MessageContextMenu } from "./message-context-menu";

/** One message with its reactions and right-click actions, plus multi-select support. */
export function MessageRow({
  chat,
  message,
  pinned,
  actions,
  selecting,
  selected,
  highlighted,
  onToggleSelect,
  onOpenMedia,
}: {
  chat: Chat;
  message: Message;
  pinned: boolean;
  actions: MessageActions;
  selecting: boolean;
  selected: boolean;
  highlighted: boolean;
  onToggleSelect: () => void;
  onOpenMedia: (item: MediaItem) => void;
}) {
  const mine = message.from === "me";
  const replied = message.replyTo ? chat.messages.find((item) => item.id === message.replyTo) : undefined;
  const reactions = Object.entries(message.reactions ?? {});

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <div
          className={cn(
            "flex flex-col rounded-2xl transition-colors duration-500",
            mine ? "items-end" : "items-start",
            highlighted && "bg-amber-100/60 ring-2 ring-amber-400/70 ring-offset-2 ring-offset-background dark:bg-amber-400/10",
          )}
          role={selecting ? "button" : undefined}
          tabIndex={selecting ? 0 : undefined}
          onClickCapture={
            selecting
              ? (event) => {
                  event.preventDefault();
                  event.stopPropagation();
                  onToggleSelect();
                }
              : undefined
          }
          onKeyDown={
            selecting
              ? (event) => {
                  if (event.key !== "Enter" && event.key !== " ") return;
                  event.preventDefault();
                  onToggleSelect();
                }
              : undefined
          }
        >
          <MessageBubble
            message={message}
            replied={replied}
            replyAuthor={replied ? (replied.from === "me" ? "Вы" : chat.name) : ""}
            selecting={selecting}
            selected={selected}
            onOpenMedia={onOpenMedia}
          />
          {!selecting && reactions.length > 0 ? (
            <div className={cn("mt-1 flex flex-wrap gap-1", mine ? "justify-end" : "justify-start")}>
              {reactions.map(([emoji, count]) => (
                <button
                  key={emoji}
                  type="button"
                  onClick={() => actions.react(message, emoji)}
                  className={cn(
                    "flex h-6 items-center gap-1 rounded-full border bg-background px-1.5 text-xs shadow-xs transition-colors hover:bg-muted",
                    message.myReaction === emoji && "border-primary/40 bg-primary/10",
                  )}
                  aria-label={`Реакция ${emoji}: ${count}`}
                >
                  {emoji}
                  <span className="tabular-nums">{count}</span>
                </button>
              ))}
            </div>
          ) : null}
        </div>
      </ContextMenuTrigger>
      <MessageContextMenu message={message} pinned={pinned} actions={actions} />
    </ContextMenu>
  );
}
