import { cn } from "cn";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu } from "@/components/ui/context-menu";

import type { Chat, MediaItem, Message } from "../domain/types";
import { FailedActions } from "./failed-actions";
import type { MessageActions } from "./message-actions";
import { MessageBubble } from "./message-bubble";
import { MessageContextMenu } from "./message-context-menu";
import { MessageReactions } from "./message-reactions";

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

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        {/* biome-ignore lint/a11y/noStaticElementInteractions: handlers exist only while selecting, and then the row has role="button". */}
        <div
          className={cn(
            "flex flex-col rounded-2xl transition-colors duration-500",
            mine ? "items-end" : "items-start",
            highlighted && "bg-muted/70 ring-1 ring-border ring-offset-2 ring-offset-background",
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
          {message.failed ? <FailedActions message={message} actions={actions} /> : null}
          {selecting ? null : <MessageReactions message={message} mine={mine} onReact={actions.react} />}
        </div>
      </ContextMenuTrigger>
      <MessageContextMenu message={message} pinned={pinned} actions={actions} />
    </ContextMenu>
  );
}
