import { type RefObject, useEffect, useState } from "react";

import { toast } from "sonner";

import { nowPlaying, playNext, registerPlayer } from "../model/playback";
import { useMessengerStore } from "../model/store";

const isAbort = (error: unknown) => error instanceof DOMException && error.name === "AbortError";

/**
 * Подписанная ссылка живёт 15 минут: не заиграло — берётся одна свежая, и запись продолжается с того же места.
 * Повторная неудача говорится вслух.
 */
async function start(media: HTMLMediaElement, freshLink: () => Promise<string | null>): Promise<void> {
  try {
    await media.play();
    return;
  } catch (error) {
    // Прерванный паузой запуск — не ошибка файла.
    if (isAbort(error)) return;
  }
  try {
    const fresh = await freshLink();
    if (fresh === null) throw new Error("нет ссылки");
    const from = media.currentTime;
    media.src = fresh;
    media.currentTime = from;
    await media.play();
  } catch (error) {
    if (!isAbort(error))
      toast.error("Запись не воспроизвелась", { description: "Проверьте соединение и попробуйте ещё раз" });
  }
}

export interface MediaPlayback {
  playing: boolean;
  /** Секунда записи и её длина; длину уточняют метаданные файла. */
  at: number;
  length: number;
  toggle: () => void;
  seek: (second: number) => void;
  /** Обработчики самого `<audio>` или `<video>`. */
  events: Pick<
    React.MediaHTMLAttributes<HTMLMediaElement>,
    "onPlay" | "onPause" | "onEnded" | "onTimeUpdate" | "onLoadedMetadata"
  >;
}

/** Play or pause a recording and follow where it is. */
export function useMediaPlayback(
  ref: RefObject<HTMLMediaElement | null>,
  seconds: number,
  messageId?: string,
): MediaPlayback {
  const chatId = useMessengerStore((state) => state.activeId);
  const refreshMedia = useMessengerStore((state) => state.refreshMedia);
  const [playing, setPlaying] = useState(false);
  const [at, setAt] = useState(0);
  const [measured, setMeasured] = useState(0);

  useEffect(() => {
    if (messageId === undefined) return;
    return registerPlayer(messageId, () => void ref.current?.play().catch(() => undefined));
  }, [messageId, ref]);

  return {
    playing,
    at,
    length: Number.isFinite(measured) && measured > 0 ? measured : seconds,
    toggle: () => {
      const media = ref.current;
      if (!media) return;
      if (media.paused) void start(media, async () => (messageId ? refreshMedia(chatId, messageId) : null));
      else media.pause();
    },
    seek: (second) => {
      if (ref.current) ref.current.currentTime = second;
      setAt(second);
    },
    events: {
      onPlay: (event) => {
        nowPlaying(event.currentTarget);
        setPlaying(true);
      },
      onPause: () => setPlaying(false),
      onEnded: (event) => {
        event.currentTarget.currentTime = 0;
        setPlaying(false);
        setAt(0);
        const chat = useMessengerStore.getState().chats.find((item) => item.id === chatId);
        if (messageId && chat) playNext(chat.messages, messageId);
      },
      onTimeUpdate: (event) => setAt(event.currentTarget.currentTime),
      onLoadedMetadata: (event) => setMeasured(event.currentTarget.duration),
    },
  };
}
