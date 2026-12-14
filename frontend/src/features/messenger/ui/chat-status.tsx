import { cn } from "cn";
import { Lock } from "lucide-react";

import type { Chat } from "../domain/types";
import { useIsTyping } from "./use-is-typing";

/** The header's second line: blocked, typing, online or seen recently. */
export function ChatStatus({ chat }: { chat: Chat }) {
  const typing = useIsTyping(chat.id);
  if (chat.blocked) {
    return (
      <p className="flex items-center gap-1 truncate text-destructive text-xs">
        <Lock className="size-3" aria-hidden="true" />
        заблокирован
      </p>
    );
  }
  const live = typing || chat.online;
  return (
    <p
      className={cn("truncate text-xs", live ? "text-emerald-600 dark:text-emerald-400" : "text-muted-foreground")}
      aria-live="polite"
    >
      {typing ? "печатает…" : chat.online ? "в сети" : "был(а) недавно"}
    </p>
  );
}
