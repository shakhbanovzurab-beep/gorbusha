import { Pin, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "cn";

import type { Message } from "../domain/types";
import { previewOf } from "./format";

const STRIPES = [
  "border-s-rose-500",
  "border-s-amber-500",
  "border-s-emerald-500",
  "border-s-sky-500",
  "border-s-violet-500",
  "border-s-fuchsia-500",
] as const;

/** The pinned-message strip above a conversation, one jump target per pin, in pin order. */
export function PinnedBar({
  messages,
  onJump,
  onUnpin,
}: {
  messages: Message[];
  onJump: (message: Message) => void;
  onUnpin: (messageId: string) => void;
}) {
  return (
    <div className="shrink-0 border-b bg-background">
      <div className="flex items-center gap-1.5 px-3 pt-2 pb-1 text-muted-foreground text-xs sm:px-4">
        <Pin className="size-3.5" aria-hidden="true" />
        <span>Закреплённые сообщения</span>
        <span className="ms-auto tabular-nums">{messages.length}</span>
      </div>
      <div className="max-h-40 overflow-y-auto">
        {messages.map((message, index) => (
          <div
            key={message.id}
            role="button"
            tabIndex={0}
            aria-label={`Перейти к закреплённому сообщению #${index + 1}`}
            onClick={() => onJump(message)}
            onKeyDown={(event) => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault();
              onJump(message);
            }}
            className={cn(
              "group flex cursor-pointer items-start gap-2 border-s-4 px-3 py-2 text-start transition-colors hover:bg-muted/40 focus-visible:bg-muted/40 focus-visible:outline-none sm:px-4",
              STRIPES[index % STRIPES.length],
            )}
          >
            <div className="min-w-0 flex-1">
              <p className="font-medium text-[11px] text-muted-foreground">
                Закреплённое сообщение #{index + 1}
              </p>
              <p className="truncate text-sm" dir="auto">
                {previewOf(message)}
              </p>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="shrink-0 opacity-70 group-hover:opacity-100"
              onClick={(event) => {
                event.stopPropagation();
                onUnpin(message.id);
              }}
              aria-label={`Открепить сообщение #${index + 1}`}
            >
              <X />
            </Button>
          </div>
        ))}
      </div>
    </div>
  );
}
