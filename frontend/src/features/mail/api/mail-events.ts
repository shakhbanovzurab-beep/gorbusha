import { apiClient } from "@/lib/api/app-client";
import { SseParser } from "@/lib/sse";

import { portalRole } from "./mail-api";

export type MailFrame = { type: string; message_id?: string; added?: number; changed?: number };

/** Повторное подключение: 2 с, 4 с … до минуты; после потери сети — сразу, как она вернётся. */
const RETRY_MIN = 2_000;
const RETRY_MAX = 60_000;

/**
 * Слушает живой поток почты аккаунта (`GET /v1/mail/events`). `onFrame` получает кадры, `onReconnect` — каждое
 * повторное подключение: кадры за время разрыва потеряны, поэтому вызывающий перечитывает данные. Возвращает отписку.
 */
export function listenMail(onFrame: (frame: MailFrame) => void, onReconnect: () => void): () => void {
  let stopped = false;
  let controller: AbortController | null = null;
  let delay = RETRY_MIN;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let connectedBefore = false;

  const schedule = () => {
    if (stopped) return;
    timer = setTimeout(() => void connect(), delay);
    delay = Math.min(delay * 2, RETRY_MAX);
  };

  async function connect() {
    controller = new AbortController();
    try {
      const { data, response } = await apiClient.GET("/v1/mail/events", {
        headers: { "X-Portal-Role": portalRole() },
        parseAs: "stream",
        signal: controller.signal,
      });
      if (!response.ok || !data) throw new Error(`mail events ${response.status}`);
      if (connectedBefore) onReconnect();
      connectedBefore = true;
      delay = RETRY_MIN;
      const reader = data.getReader();
      const decoder = new TextDecoder();
      const parser = new SseParser();
      for (let chunk = await reader.read(); !chunk.done; chunk = await reader.read()) {
        for (const event of parser.push(decoder.decode(chunk.value, { stream: true }))) {
          const frame = frameOf(event.data);
          if (frame) onFrame(frame);
        }
      }
    } catch {
      // Обрыв, сон ноутбука или ответ сервера с ошибкой: переподключаемся по нарастающей паузе.
    }
    schedule();
  }

  const online = () => {
    if (stopped) return;
    clearTimeout(timer);
    controller?.abort();
    delay = RETRY_MIN;
  };
  window.addEventListener("online", online);
  void connect();

  return () => {
    stopped = true;
    clearTimeout(timer);
    controller?.abort();
    window.removeEventListener("online", online);
  };
}

function frameOf(data: string): MailFrame | null {
  try {
    const parsed: unknown = JSON.parse(data);
    return parsed && typeof parsed === "object" && "type" in parsed ? (parsed as MailFrame) : null;
  } catch {
    return null;
  }
}
