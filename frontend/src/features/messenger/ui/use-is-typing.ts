import { useEffect, useState } from "react";

import { useMessengerStore } from "../model/store";

/** Whether the other side of this chat is typing now; it switches itself off when it lapses. */
export function useIsTyping(chatId: string): boolean {
  const until = useMessengerStore((state) => state.typingUntil[chatId] ?? 0);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const left = until - Date.now();
    if (left <= 0) return;
    const timer = window.setTimeout(() => setNow(Math.max(Date.now(), until)), left);
    return () => window.clearTimeout(timer);
  }, [until]);
  return until > now;
}
