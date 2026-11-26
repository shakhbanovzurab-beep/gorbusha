import { cn } from "cn";
import { Check, CheckCheck, Loader2 } from "lucide-react";

import type { MediaItem, Message } from "../domain/types";
import { clock, duration, previewOf } from "./format";
import { MessageContent } from "./message-content";

/** The tick and the time under a message, plus the spoken duration of voice messages. */
function MessageMeta({
  message,
  mine,
  bare,
  media,
}: {
  message: Message;
  mine: boolean;
  bare: boolean;
  media: boolean;
}) {
  return (
    <div
      className={cn(
        "mt-1 flex items-center justify-end gap-1 text-[10px]",
        bare ? "text-muted-foreground" : mine ? "text-muted-foreground" : "text-primary-foreground/70",
        media ? "px-1.5 pb-0.5" : "px-0.5",
      )}
    >
      <span className="tabular-nums">{clock(message.at)}</span>
      {message.editedAt ? <span className="opacity-80">изм.</span> : null}
      {mine ? (
        message.uploading ? (
          <Loader2 className="size-3.5 shrink-0 animate-spin" aria-label="Загружается" />
        ) : message.read ? (
          <CheckCheck className="size-3.5 shrink-0" aria-label="Прочитано" />
        ) : (
          <Check className="size-3.5 shrink-0" aria-label="Отправлено" />
        )
      ) : null}
      {message.kind === "audio" || message.kind === "videoNote" ? (
        <span className="sr-only">Длительность {duration(message.duration)}</span>
      ) : null}
    </div>
  );
}

/** The corner of the bubble that quotes the message being answered. */
function ReplyPreview({
  replied,
  replyAuthor,
  mine,
  bare,
}: {
  replied: Message;
  replyAuthor: string;
  mine: boolean;
  bare: boolean;
}) {
  return (
    <div
      className={cn(
        "mb-1.5 rounded-lg border-s-2 px-2 py-1 text-xs",
        mine
          ? "border-primary/40 bg-muted/70 text-muted-foreground"
          : "border-primary-foreground/40 bg-primary-foreground/10 text-primary-foreground/80",
        bare && "m-1.5 mb-0",
      )}
    >
      <span className={cn("block font-medium", mine ? "text-foreground/80" : "text-primary-foreground")}>
        {replyAuthor}
      </span>
      <span className="line-clamp-2">{previewOf(replied).replace(/^Вы: /, "")}</span>
    </div>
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

function ForwardedLabel({ from, mine, bare }: { from: string; mine: boolean; bare: boolean }) {
  return (
    <p
      className={cn(
        "mb-1 px-0.5 text-xs",
        mine ? "text-muted-foreground" : "text-primary-foreground/70",
        bare && "m-1.5 mb-0",
      )}
    >
      Переслано от {from}
    </p>
  );
}

/** Which rendering style the message kind needs; the branches stay out of the component body. */
function describeMessage(message: Message) {
  const mine = message.from === "me";
  const media = message.kind === "image" || message.kind === "video";
  const bare = message.kind === "videoNote" || message.kind === "location" || media;
  return { mine, media, bare };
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
  replied,
  replyAuthor,
  selecting,
  selected,
  onOpenMedia,
}: {
  message: Message;
  replied?: Message;
  replyAuthor: string;
  selecting: boolean;
  selected: boolean;
  onOpenMedia: (item: MediaItem) => void;
}) {
  const { mine, media, bare } = describeMessage(message);

  return (
    <div
      className={cn(
        // Полная ширина строки: иначе `max-w-[82%]` у пузыря считается от ширины, которую сам текст
        // и задаёт, и сообщение ломается на 3–4 символа.
        "flex w-full animate-in duration-200 fade-in-0 slide-in-from-bottom-1",
        mine ? "justify-end" : "justify-start",
      )}
    >
      <div className={bubbleClassName(message, mine, bare)}>
        {selecting ? <SelectionBadge selected={selected} /> : null}
        {replied ? <ReplyPreview replied={replied} replyAuthor={replyAuthor} mine={mine} bare={bare} /> : null}
        {message.forwardedFrom ? <ForwardedLabel from={message.forwardedFrom} mine={mine} bare={bare} /> : null}
        <MessageContent message={message} mine={mine} onOpenMedia={onOpenMedia} />
        <MessageMeta message={message} mine={mine} bare={bare} media={media} />
      </div>
    </div>
  );
}
