import type { RefObject } from "react";

import { toast } from "sonner";

import { useMessengerStore } from "../model/store";

const UNPLAYABLE = "Не удалось воспроизвести: файл недоступен или его формат не поддерживает этот браузер";

/**
 * Play or pause a media message. A signed link lives 15 minutes: when playing fails, one fresh
 * link is asked for and playing is tried again; a second failure is said aloud, not swallowed.
 */
export function useMediaPlayback(ref: RefObject<HTMLMediaElement | null>, messageId?: string): () => Promise<void> {
  const chatId = useMessengerStore((state) => state.activeId);
  const refreshMedia = useMessengerStore((state) => state.refreshMedia);

  return async () => {
    const media = ref.current;
    if (!media) return;
    if (!media.paused) {
      media.pause();
      return;
    }
    try {
      await media.play();
      return;
    } catch (error) {
      // Прерванный паузой запуск — не ошибка файла.
      if (error instanceof DOMException && error.name === "AbortError") return;
    }
    try {
      const fresh = messageId ? await refreshMedia(chatId, messageId) : null;
      if (fresh) {
        media.src = fresh;
        media.load();
        await media.play();
        return;
      }
    } catch {
      // Свежая ссылка тоже не помогла: ниже человек узнает об этом.
    }
    toast.error(UNPLAYABLE);
  };
}
