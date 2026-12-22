import { useState } from "react";

import { useMessengerStore } from "../model/store";

/**
 * Подписанная ссылка файла живёт 15 минут, а лента открыта часами: на ошибке загрузки берётся свежая. Второй
 * раз подряд для той же ссылки не просим — значит, дело не в сроке.
 */
export function useFreshLink(messageId: string, url: string): () => void {
  const chatId = useMessengerStore((state) => state.activeId);
  const refreshMedia = useMessengerStore((state) => state.refreshMedia);
  const [asked, setAsked] = useState<string | null>(null);
  return () => {
    if (asked !== null || url.startsWith("blob:")) return;
    setAsked(url);
    void refreshMedia(chatId, messageId).catch(() => undefined);
  };
}
