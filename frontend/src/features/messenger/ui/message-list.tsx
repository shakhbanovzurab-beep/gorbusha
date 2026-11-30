import { useEffect, useRef, useState } from "react";

import type { Chat, MediaItem } from "../domain/types";
import { dayLabel } from "./format";
import type { MessageActions } from "./message-actions";
import { MessageRow } from "./message-row";

/** The scrollable conversation with day separators, always pinned to the newest message. */
export function MessageList({
  chat,
  actions,
  pinnedIds,
  focusId,
  focusNonce,
  onFocusDone,
  selectedIds,
  onToggleSelect,
  onOpenMedia,
}: {
  chat: Chat;
  actions: MessageActions;
  pinnedIds: readonly string[];
  focusId?: string | null;
  focusNonce?: number;
  onFocusDone?: () => void;
  selectedIds: Set<string> | null;
  onToggleSelect: (id: string) => void;
  onOpenMedia: (item: MediaItem) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const focusRef = useRef(focusId);
  const lastChat = useRef(chat.id);
  const atBottom = useRef(true);
  const done = useRef(onFocusDone);
  const [highlight, setHighlight] = useState<string | null>(null);
  const selecting = selectedIds !== null;
  done.current = onFocusDone;

  useEffect(() => {
    focusRef.current = focusId;
  }, [focusId]);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const changed = lastChat.current !== chat.id;
    lastChat.current = chat.id;
    if (changed || atBottom.current) {
      if (!focusRef.current || changed) {
        element.scrollTop = element.scrollHeight;
        atBottom.current = true;
      }
    }
  }, [chat.id, chat.messages.length]);

  useEffect(() => {
    if (!focusId) {
      setHighlight(null);
      return;
    }
    const target = containerRef.current?.querySelector<HTMLElement>(
      `[data-message-id="${focusId}"]`,
    );
    if (!target) return;
    target.scrollIntoView({ behavior: "smooth", block: "center" });
    setHighlight(focusId);
    const timer = window.setTimeout(() => {
      setHighlight(null);
      done.current?.();
    }, 1800);
    return () => window.clearTimeout(timer);
  }, [focusId, focusNonce, chat.messages.length]);

  return (
    <div
      ref={containerRef}
      onScroll={(event) => {
        const element = event.currentTarget;
        atBottom.current = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
      }}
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
              <div
                className={newAuthor ? "mt-2" : undefined}
                data-message-id={message.id}
              >
                <MessageRow
                  chat={chat}
                  message={message}
                  pinned={pinnedIds.includes(message.id)}
                  actions={actions}
                  selecting={selecting}
                  selected={selectedIds?.has(message.id) ?? false}
                  highlighted={highlight === message.id}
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
