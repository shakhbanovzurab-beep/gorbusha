import { useEffect, useState } from "react";

import { FileText, Film, Image, List, MapPin, MessageSquareText, Mic, Phone, PinOff } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "cn";

import type { Message } from "../domain/types";
import { previewOf } from "./format";

function PinnedThumbnail({ message }: { message: Message }) {
  const image = message.kind === "image" ? message.url : null;
  const Icon =
    message.kind === "image"
      ? Image
      : message.kind === "video" || message.kind === "videoNote"
        ? Film
        : message.kind === "document"
          ? FileText
          : message.kind === "location"
            ? MapPin
            : message.kind === "audio"
              ? Mic
              : message.kind === "call"
                ? Phone
                : MessageSquareText;

  return (
    <span className="flex size-10 shrink-0 items-center justify-center overflow-hidden rounded-md border bg-muted text-muted-foreground">
      {image ? <img src={image} alt="" className="size-full object-cover" /> : <Icon className="size-4" />}
    </span>
  );
}

/** One plaque above the conversation; its list holds every pin in pin order. */
export function PinnedBar({
  messages,
  onJump,
  onUnpin,
}: {
  messages: Message[];
  onJump: (message: Message) => void;
  onUnpin: (messageId: string) => void;
}) {
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setActive((current) => Math.min(current, Math.max(messages.length - 1, 0)));
  }, [messages.length]);

  const current = messages[active] ?? messages[0];
  if (!current) return null;

  const jump = (message: Message) => {
    setOpen(false);
    onJump(message);
  };

  return (
    <div className="flex min-h-[4.25rem] shrink-0 items-center gap-3 border-b bg-background px-3 py-2.5 sm:px-4">
      <button
        type="button"
        onClick={() => jump(current)}
        className="flex min-w-0 flex-1 items-center gap-3 rounded-lg text-start outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label={`Перейти к закреплённому сообщению #${active + 1}`}
      >
        <PinnedThumbnail message={current} />
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium text-primary text-sm">
            Закреплённое сообщение
            {messages.length > 1 ? ` · ${active + 1}/${messages.length}` : ""}
          </span>
          <span className="block truncate text-foreground text-sm" dir="auto">
            {previewOf(current)}
          </span>
        </span>
      </button>

      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button type="button" variant="ghost" size="icon-sm" aria-label="Все закреплённые сообщения">
            <List />
          </Button>
        </PopoverTrigger>
        <PopoverContent align="end" className="w-80 p-1">
          <p className="px-2 py-1.5 font-medium text-muted-foreground text-xs">
            Закреплённые сообщения · {messages.length}
          </p>
          <div className="flex max-h-72 flex-col overflow-y-auto">
            {messages.map((message, index) => (
              <div
                key={message.id}
                className={cn(
                  "flex items-center gap-2 rounded-md px-1.5 py-1.5 hover:bg-muted/60",
                  index === active && "bg-muted/60",
                )}
              >
                <button
                  type="button"
                  onClick={() => {
                    setActive(index);
                    jump(message);
                  }}
                  className="flex min-w-0 flex-1 items-center gap-2 rounded-md text-start outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <PinnedThumbnail message={message} />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium text-[11px] text-muted-foreground">
                      Закреплённое сообщение #{index + 1}
                    </span>
                    <span className="block truncate text-foreground text-sm" dir="auto">
                      {previewOf(message)}
                    </span>
                  </span>
                </button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => onUnpin(message.id)}
                  aria-label={`Открепить сообщение #${index + 1}`}
                >
                  <PinOff />
                </Button>
              </div>
            ))}
          </div>
        </PopoverContent>
      </Popover>
    </div>
  );
}
