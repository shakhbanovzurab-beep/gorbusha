import { create } from "zustand";

import type { Message } from "../domain/types";

const RATES: readonly number[] = [1, 1.5, 2];
const RATE_KEY = "gorbusha.messenger.rate.v1";

function storedRate(): number {
  try {
    const rate = Number(localStorage.getItem(RATE_KEY));
    return RATES.find((known) => known === rate) ?? 1;
  } catch {
    return 1;
  }
}

/** Скорость голосовых и видеосообщений: одна на все, как человек выбрал в прошлый раз. */
export const usePlaybackRate = create<{ rate: number }>(() => ({ rate: storedRate() }));

export function nextRate(): void {
  const { rate } = usePlaybackRate.getState();
  const next = RATES[(RATES.indexOf(rate) + 1) % RATES.length];
  usePlaybackRate.setState({ rate: next });
  if (current) current.playbackRate = next;
  try {
    localStorage.setItem(RATE_KEY, String(next));
  } catch {
    // Хранилище недоступно: скорость останется до закрытия вкладки.
  }
}

let current: HTMLMediaElement | null = null;
const players = new Map<string, () => void>();

/** Запись начала играть: прежняя замолкает — двух голосов сразу не бывает. */
export function nowPlaying(media: HTMLMediaElement): void {
  if (current !== media) current?.pause();
  current = media;
  media.playbackRate = usePlaybackRate.getState().rate;
}

/** Замолчать: начался звонок или запись. */
export function stopPlayback(): void {
  current?.pause();
}

/** Плеер сообщения на экране; возвращает снятие с учёта. */
export function registerPlayer(messageId: string, play: () => void): () => void {
  players.set(messageId, play);
  return () => {
    if (players.get(messageId) === play) players.delete(messageId);
  };
}

/** Следующая запись того же автора сразу за этой: их слушают подряд. */
export function followingRecording(messages: readonly Message[], messageId: string): Message | null {
  const index = messages.findIndex((message) => message.id === messageId);
  const next = index < 0 ? undefined : messages[index + 1];
  if (!next || next.from !== messages[index].from) return null;
  return next.kind === "audio" || next.kind === "videoNote" ? next : null;
}

export function playNext(messages: readonly Message[], messageId: string): void {
  const next = followingRecording(messages, messageId);
  if (next) players.get(next.id)?.();
}
