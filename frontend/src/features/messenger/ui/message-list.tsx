import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { ArrowDown } from "lucide-react";

import type { Chat, MediaItem } from "../domain/types";
import { useMessengerStore } from "../model/store";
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
  const selecting = selectedIds !== null;
  const loadOlder = useMessengerStore((state) => state.loadOlder);
  // Высота ленты до подгрузки старых сообщений: после неё позиция чтения сохраняется.
  const anchor = useRef<number | null>(null);
  // Есть ли что подгружать выше — своё для каждой беседы.
  const more = useRef({ chatId: chat.id, has: true });
  const [away, setAway] = useState(false);
  const oldestId = chat.messages[0]?.id;

  useLayoutEffect(() => {
    const element = containerRef.current;
    if (!element || anchor.current === null || oldestId === undefined) return;
    element.scrollTop += element.scrollHeight - anchor.current;
    anchor.current = null;
  }, [oldestId]);

  const older = (element: HTMLDivElement) => {
    if (more.current.chatId !== chat.id) more.current = { chatId: chat.id, has: true };
    if (element.scrollTop > 160 || !more.current.has || anchor.current !== null) return;
    anchor.current = element.scrollHeight;
    const chatId = chat.id;
    void loadOlder(chatId)
      .then((hasMore) => {
        if (more.current.chatId === chatId) more.current = { chatId, has: hasMore };
      })
      .catch(() => undefined)
      .finally(() => {
        // Ничего не пришло — лента не сдвинулась, якорь больше не нужен.
        if (containerRef.current?.scrollHeight === anchor.current) anchor.current = null;
      });
  };

  useEffect(() => {
    done.current = onFocusDone;
  }, [onFocusDone]);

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
    if (!focusId) return;
    const target = containerRef.current?.querySelector<HTMLElement>(`[data-message-id="${focusId}"]`);
    if (!target) return;
    target.scrollIntoView({ behavior: "smooth", block: "center" });
    const timer = window.setTimeout(() => done.current?.(), 1800);
    return () => window.clearTimeout(timer);
  }, [focusId, focusNonce, chat.messages.length]);

  const pinned = new Set(pinnedIds);

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div
        ref={containerRef}
        onScroll={(event) => {
          const element = event.currentTarget;
          atBottom.current = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
          if (away === atBottom.current) setAway(!atBottom.current);
          older(element);
        }}
        role="log"
        aria-label={`Переписка с «${chat.name}»`}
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
                <div className={newAuthor ? "mt-2" : undefined} data-message-id={message.id}>
                  <MessageRow
                    chat={chat}
                    message={message}
                    pinned={pinned.has(message.id)}
                    actions={actions}
                    selecting={selecting}
                    selected={selectedIds?.has(message.id) ?? false}
                    highlighted={focusId === message.id}
                    onToggleSelect={() => onToggleSelect(message.id)}
                    onOpenMedia={onOpenMedia}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>
      {away ? (
        <button
          type="button"
          aria-label="К последним сообщениям"
          onClick={() => {
            const element = containerRef.current;
            element?.scrollTo({ top: element.scrollHeight, behavior: "smooth" });
          }}
          className="absolute end-4 bottom-4 flex size-10 items-center justify-center rounded-full border bg-background text-muted-foreground shadow-md transition-colors hover:text-foreground"
        >
          <ArrowDown className="size-5" />
          {chat.unread > 0 ? (
            <span className="absolute -top-1.5 -end-1.5 min-w-5 rounded-full bg-primary px-1 text-center font-medium text-[11px] text-primary-foreground tabular-nums">
              {chat.unread}
            </span>
          ) : null}
        </button>
      ) : null}
    </div>
  );
}
