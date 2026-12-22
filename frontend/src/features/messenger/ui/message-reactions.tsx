import { cn } from "cn";

import { reactionsOf } from "../domain/reactions";
import type { Message } from "../domain/types";

/** The emoji at the foot of a bubble with their counts; a tap adds or takes back one's own. */
export function MessageReactions({
  message,
  onDark,
  onReact,
}: {
  message: Message;
  onDark: boolean;
  onReact: (message: Message, emoji: string) => void;
}) {
  const reactions = reactionsOf(message);
  if (reactions.length === 0) return null;
  const quiet = onDark ? "bg-primary-foreground/15 hover:bg-primary-foreground/25" : "bg-muted hover:bg-muted/70";
  const own = onDark
    ? "bg-primary-foreground text-primary hover:bg-primary-foreground/90"
    : "bg-primary text-primary-foreground hover:bg-primary/90";
  return (
    <div className="flex min-w-0 flex-wrap gap-1">
      {reactions.map(([emoji, count]) => (
        <button
          key={emoji}
          type="button"
          onClick={() => onReact(message, emoji)}
          className={cn(
            "flex h-7 items-center gap-1 rounded-full px-2 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            message.myReaction === emoji ? own : quiet,
          )}
          aria-pressed={message.myReaction === emoji}
          aria-label={`Реакция ${emoji}: ${count}`}
        >
          <span className="text-base leading-none">{emoji}</span>
          <span className="tabular-nums">{count}</span>
        </button>
      ))}
    </div>
  );
}
