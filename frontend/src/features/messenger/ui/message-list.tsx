import { type RefObject, useImperativeHandle, useRef } from "react";

import { ArrowDown } from "lucide-react";

import { Spinner } from "@/components/ui/spinner";

import { messageStatus } from "../domain/message-status";
import type { Chat, MediaItem } from "../domain/types";
import type { MessageActions } from "./message-actions";
import { MessageRow } from "./message-row";
import { rowKey, timelineOf } from "./timeline";
import { useMessageScroll } from "./use-message-scroll";

export interface MessageListHandle {
  /** Показать сообщение посередине; false — его нет среди загруженных. */
  scrollTo: (messageId: string) => boolean;
}

function UnreadDivider() {
  return (
    <div data-unread-divider className="my-2 flex items-center gap-3 text-primary text-xs">
      <span className="h-px flex-1 bg-primary/30" />
      Новые сообщения
      <span className="h-px flex-1 bg-primary/30" />
    </div>
  );
}

/** The scrollable conversation with sticky dates, pinned to the newest message while the person is there. */
export function MessageList({
  chat,
  actions,
  highlightedId,
  selectedIds,
  onOpenMedia,
  handle,
}: {
  chat: Chat;
  actions: MessageActions;
  highlightedId: string | null;
  selectedIds: Set<string> | null;
  onOpenMedia: (item: MediaItem) => void;
  handle: RefObject<MessageListHandle | null>;
}) {
  const container = useRef<HTMLDivElement>(null);
  const { away, onScroll, scrollTo, scrollDown } = useMessageScroll(chat, container);
  useImperativeHandle(handle, () => ({ scrollTo }));
  const byId = new Map(chat.messages.map((message) => [message.id, message]));
  const pinned = new Set(chat.pinnedMessageIds);

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div
        ref={container}
        onScroll={onScroll}
        role="log"
        aria-label={`Переписка с «${chat.name}»`}
        // biome-ignore lint/a11y/noNoninteractiveTabindex: прокручиваемую ленту читают и с клавиатуры.
        tabIndex={0}
        className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden overscroll-contain bg-gradient-to-b from-muted/30 to-background px-3 py-4 outline-none [overflow-anchor:none] focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset sm:px-5"
      >
        <div className="flex min-h-full flex-col justify-end">
          {chat.hasOlder || !chat.loaded ? (
            // Пока начало ленты за экраном, индикатор не рисуется и не крутится впустую.
            <div className="flex h-10 shrink-0 items-center justify-center [content-visibility:auto]">
              <Spinner aria-label="Загружаем переписку…" />
            </div>
          ) : null}
          {chat.loaded && chat.messages.length === 0 ? (
            <p className="m-auto rounded-2xl bg-muted/60 px-4 py-3 text-center text-muted-foreground text-sm">
              Сообщений пока нет. Напишите первым
            </p>
          ) : null}
          {timelineOf(chat.messages, chat.dividerSeq).map((day) => (
            <section key={day.label} aria-label={day.label} className="flex flex-col gap-1">
              <p className="pointer-events-none sticky top-0 z-10 mx-auto my-2 rounded-full bg-background/90 px-3 py-1 text-muted-foreground text-xs shadow-xs ring-1 ring-border">
                {day.label}
              </p>
              {day.rows.map(({ message, newAuthor, divider }) => (
                <div key={rowKey(message)} className={newAuthor ? "mt-2" : undefined} data-message-id={message.id}>
                  {divider ? <UnreadDivider /> : null}
                  <MessageRow
                    message={message}
                    status={messageStatus(message, chat)}
                    replied={message.replyTo ? byId.get(message.replyTo) : undefined}
                    peerName={chat.name}
                    actions={actions}
                    pinned={pinned.has(message.id)}
                    selected={selectedIds?.has(message.id) ?? null}
                    highlighted={highlightedId === message.id}
                    onOpenMedia={onOpenMedia}
                  />
                </div>
              ))}
            </section>
          ))}
        </div>
      </div>
      {away ? (
        <button
          type="button"
          aria-label={
            chat.unread > 0 ? `К последним сообщениям, непрочитанных: ${chat.unread}` : "К последним сообщениям"
          }
          onClick={scrollDown}
          className="absolute end-4 bottom-4 flex size-11 items-center justify-center rounded-full border bg-background text-muted-foreground shadow-md transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/40"
        >
          <ArrowDown className="size-5" aria-hidden="true" />
          {chat.unread > 0 ? (
            <span className="absolute -end-1.5 -top-1.5 min-w-5 rounded-full bg-primary px-1 text-center font-medium text-[11px] text-primary-foreground tabular-nums">
              {chat.unread}
            </span>
          ) : null}
        </button>
      ) : null}
    </div>
  );
}
