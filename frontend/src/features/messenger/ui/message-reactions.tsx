import { cn } from "cn";

import type { Message } from "../domain/types";

/** The emoji under a message with their counts; a tap adds or takes back one's own. */
export function MessageReactions({
  message,
  mine,
  onReact,
}: {
  message: Message;
  mine: boolean;
  onReact: (message: Message, emoji: string) => void;
}) {
  const reactions = Object.entries(message.reactions ?? {});
  if (reactions.length === 0) return null;
  return (
    <div className={cn("mt-1 flex flex-wrap gap-1", mine ? "justify-end" : "justify-start")}>
      {reactions.map(([emoji, count]) => (
        <button
          key={emoji}
          type="button"
          onClick={() => onReact(message, emoji)}
          className={cn(
            "flex h-7 items-center gap-1 rounded-full border bg-background px-2 text-xs shadow-xs transition-colors hover:bg-muted",
            message.myReaction === emoji && "border-primary/40 bg-primary/10",
          )}
          aria-pressed={message.myReaction === emoji}
          aria-label={`Реакция ${emoji}: ${count}`}
        >
          {emoji}
          <span className="tabular-nums">{count}</span>
        </button>
      ))}
    </div>
  );
}
