import { cn } from "cn";

import type { Chat } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { useIsTyping } from "./use-is-typing";

const QUIET = "text-muted-foreground";
const LIVELY = "text-emerald-700 dark:text-emerald-400";

function statusOf(chat: Chat, connected: boolean, typing: boolean): { text: string; tone: string } {
  if (chat.blocked) return { text: "заблокирован", tone: "text-destructive" };
  // Без связи прежнее «в сети» уже ничего не значит.
  if (!connected) return { text: "соединение…", tone: QUIET };
  if (typing) return { text: "печатает…", tone: LIVELY };
  return chat.online ? { text: "в сети", tone: LIVELY } : { text: "не в сети", tone: QUIET };
}

/** The header's second line: blocked, connecting, typing, online or not. */
export function ChatStatus({ chat }: { chat: Chat }) {
  const typing = useIsTyping(chat.id);
  const connected = useMessengerStore((state) => state.connected);
  const { text, tone } = statusOf(chat, connected, typing);
  return (
    <p className={cn("truncate text-xs", tone)} aria-live="polite">
      {text}
    </p>
  );
}
