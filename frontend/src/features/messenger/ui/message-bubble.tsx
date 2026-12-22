import { cn } from "cn";
import { Check } from "lucide-react";

import { emojiScale } from "../domain/emoji";
import type { MessageStatus } from "../domain/message-status";
import { hasReactions } from "../domain/reactions";
import type { Message, OpenedItem } from "../domain/types";
import { DeliveryMark } from "./delivery-mark";
import { clock, duration, previewOf } from "./format";
import type { MessageActions } from "./message-actions";
import { MessageContent } from "./message-content";
import { MessageReactions } from "./message-reactions";

interface Shown {
  message: Message;
  status: MessageStatus | null;
}

/** The tick and the time under a message, plus the spoken duration of voice messages. */
function MessageMeta({ message, status, onDark, media }: Shown & { onDark: boolean; media: boolean }) {
  return (
    <div
      className={cn(
        "mt-1 flex shrink-0 items-center justify-end gap-1 text-[11px]",
        onDark ? "text-primary-foreground/75" : "text-muted-foreground",
        media ? "px-1.5 pb-0.5" : "px-0.5",
      )}
    >
      {message.editedAt ? <span>изменено</span> : null}
      <time dateTime={new Date(message.at).toISOString()} className="tabular-nums">
        {clock(message.at)}
      </time>
      {status ? <DeliveryMark status={status} uploading={message.uploading} /> : null}
      {message.kind === "audio" || message.kind === "videoNote" ? (
        <span className="sr-only">Длительность {duration(message.duration)}</span>
      ) : null}
    </div>
  );
}

function authorOf(replied: Message | undefined, peerName: string): string {
  if (!replied) return "Ответ на сообщение";
  return replied.from === "me" ? "Вы" : peerName;
}

/** The corner of the bubble that quotes the message being answered; a tap shows that message. */
function ReplyPreview({
  replyTo,
  replied,
  peerName,
  onDark,
  bare,
  onJump,
}: {
  replyTo: string;
  replied: Message | undefined;
  peerName: string;
  onDark: boolean;
  bare: boolean;
  onJump: (messageId: string) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onJump(replyTo)}
      className={cn(
        "mb-1.5 block w-full rounded-lg border-s-2 px-2 py-1 text-start text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        onDark
          ? "border-primary-foreground/50 bg-primary-foreground/10 text-primary-foreground/80 hover:bg-primary-foreground/20"
          : "border-primary/40 bg-muted/70 text-muted-foreground hover:bg-muted",
        bare && "mb-1",
      )}
    >
      <span className={cn("block truncate font-medium", onDark ? "text-primary-foreground" : "text-foreground/80")}>
        {authorOf(replied, peerName)}
      </span>
      <span className="line-clamp-2 break-words">{replied ? previewOf(replied) : "Показать"}</span>
    </button>
  );
}

/** The tick mark that shows a selected message while the person is choosing messages. */
function SelectionBadge({ selected }: { selected: boolean }) {
  return (
    <span
      className={cn(
        "absolute -top-2 -end-2 z-10 flex size-5 items-center justify-center rounded-full border-2 border-background shadow-xs",
        selected ? "bg-primary text-primary-foreground" : "bg-background ring-1 ring-border",
      )}
      aria-hidden="true"
    >
      {selected ? <Check className="size-3" /> : null}
    </span>
  );
}

function ForwardedLabel({ from, onDark }: { from: string; onDark: boolean }) {
  return (
    <p className={cn("mb-1 px-0.5 text-xs", onDark ? "text-primary-foreground/75" : "text-muted-foreground")}>
      Переслано от {from}
    </p>
  );
}

/** Which rendering style the message kind needs; the branches stay out of the component body. */
function describeMessage(message: Message) {
  const mine = message.from === "me";
  // Фото с подписью — обычный пузырь: подписи нужна подложка.
  const media = (message.kind === "image" || message.kind === "video") && !message.caption;
  // Одни эмодзи (до трёх) рисуются крупно и без подложки, как в Telegram.
  const emoji = message.kind === "text" && emojiScale(message.text) !== null;
  // Реакции живут внутри оболочки, поэтому с ними её получает сообщение любого вида.
  const reacted = hasReactions(message);
  const bare = !reacted && (message.kind === "videoNote" || message.kind === "location" || media || emoji);
  // Время встаёт в строку с коротким текстом и переходит под длинный; с реакциями — в их строку.
  return { mine, media, bare, reacted, inline: message.kind === "text" && !bare && !reacted };
}

function bubbleClassName(message: Message, mine: boolean, bare: boolean) {
  if (bare) return "relative max-w-[min(82%,34rem)] text-sm";
  return cn(
    "relative max-w-[min(82%,34rem)] rounded-2xl text-sm shadow-xs",
    mine
      ? "rounded-br-md bg-card text-foreground ring-1 ring-border"
      : "rounded-bl-md bg-primary text-primary-foreground",
    message.kind === "text" || message.kind === "audio" || message.kind === "document" ? "p-2.5" : "p-1.5",
  );
}

/** One message of any kind: text, photo, video, file, voice, video note or location. */
export function MessageBubble({
  message,
  status,
  replied,
  peerName,
  selected,
  actions,
  onOpen,
}: Shown & {
  replied: Message | undefined;
  peerName: string;
  /** null — сообщения сейчас не выбирают. */
  selected: boolean | null;
  actions: MessageActions;
  onOpen: (item: OpenedItem) => void;
}) {
  const { mine, media, bare, reacted, inline } = describeMessage(message);
  const onDark = !mine && !bare;

  return (
    <div
      className={cn(
        // Полная ширина строки: иначе `max-w-[82%]` у пузыря считается от ширины, которую сам текст
        // и задаёт, и сообщение ломается на 3–4 символа.
        "flex w-full",
        mine ? "justify-end" : "justify-start",
      )}
    >
      <div className={bubbleClassName(message, mine, bare)}>
        {selected === null ? null : <SelectionBadge selected={selected} />}
        {message.replyTo ? (
          <ReplyPreview
            replyTo={message.replyTo}
            replied={replied}
            peerName={peerName}
            onDark={onDark}
            bare={bare}
            onJump={actions.jump}
          />
        ) : null}
        {message.forwardedFrom ? <ForwardedLabel from={message.forwardedFrom} onDark={onDark} /> : null}
        <div className={inline ? "flex flex-wrap items-end justify-end gap-x-2.5" : undefined}>
          <MessageContent message={message} mine={mine} onOpen={onOpen} onCallBack={actions.callBack} />
          <div className={reacted ? "mt-1.5 flex items-end justify-between gap-3" : "contents"}>
            <MessageReactions message={message} onDark={onDark} onReact={actions.react} />
            <MessageMeta message={message} status={status} onDark={onDark} media={media} />
          </div>
        </div>
      </div>
    </div>
  );
}
