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
    <span className="flex size-8 shrink-0 items-center justify-center overflow-hidden rounded-md border bg-muted text-muted-foreground">
      {image ? <img src={image} alt="" className="size-full object-cover" /> : <Icon className="size-4" />}
    </span>
  );
}

/** The pinned rail: one dash per pin, the active one in the platform accent. */
function PinnedRail({ count, active }: { count: number; active: number }) {
  if (count < 2) return null;
  return (
    <span className="flex h-11 w-1 shrink-0 flex-col-reverse justify-center gap-[2px]" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <span
          key={index}
          className={cn(
            "min-h-[2px] flex-1 rounded-full transition-colors",
            index === active ? "bg-primary" : "bg-primary/20",
          )}
        />
      ))}
    </span>
  );
}

/** One plaque above the conversation; a click advances to the next pin, the rail shows which one. */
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

  const advance = () => {
    const next = messages.length > 1 ? (active + 1) % messages.length : active;
    setActive(next);
    jump(messages[next] ?? current);
  };

  return (
    <div className="flex min-h-14 shrink-0 items-center gap-3 border-b bg-background px-3 py-2 sm:px-4">
      <PinnedRail count={messages.length} active={active} />
      <button
        type="button"
        onClick={advance}
        className="flex min-w-0 flex-1 items-center gap-3 rounded-lg text-start outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label="Следующее закреплённое сообщение"
      >
        <PinnedThumbnail message={current} />
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium text-primary text-sm">Закреплённое сообщение</span>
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
