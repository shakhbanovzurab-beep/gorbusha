import { useEffect, useRef } from "react";

import type { Chat, MediaItem } from "../domain/types";
import { dayLabel } from "./format";
import type { MessageActions } from "./message-actions";
import { MessageRow } from "./message-row";

/** The scrollable conversation with day separators, always pinned to the newest message. */
export function MessageList({
  chat,
  actions,
  pinnedId,
  selectedIds,
  onToggleSelect,
  onOpenMedia,
}: {
  chat: Chat;
  actions: MessageActions;
  pinnedId?: string | null;
  selectedIds: Set<string> | null;
  onToggleSelect: (id: string) => void;
  onOpenMedia: (item: MediaItem) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const selecting = selectedIds !== null;

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    element.scrollTop = element.scrollHeight;
  }, [chat.id, chat.messages.length]);

  return (
    <div
      ref={containerRef}
      className="min-h-0 flex-1 overflow-y-auto bg-gradient-to-b from-muted/30 to-background px-3 py-4 sm:px-5"
    >
      <div className="flex min-h-full flex-col justify-end gap-1">
        {chat.messages.map((message, index) => {
          const previous = chat.messages[index - 1];
          const newDay = !previous || dayLabel(previous.at) !== dayLabel(message.at);
          const newAuthor = previous && previous.from !== message.from;
          return (
            <div key={message.id} className="contents">
              {newDay ? (
                <div className="my-2 flex justify-center">
                  <span className="rounded-full bg-background/80 px-3 py-1 text-muted-foreground text-xs shadow-xs ring-1 ring-border">
                    {dayLabel(message.at)}
                  </span>
                </div>
              ) : null}
              <div className={newAuthor ? "mt-2" : undefined}>
                <MessageRow
                  chat={chat}
                  message={message}
                  pinned={pinnedId === message.id}
                  actions={actions}
                  selecting={selecting}
                  selected={selectedIds?.has(message.id) ?? false}
                  onToggleSelect={() => onToggleSelect(message.id)}
                  onOpenMedia={onOpenMedia}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
