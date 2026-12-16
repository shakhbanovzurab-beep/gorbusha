import { type SseEvent, SseParser } from "@/lib/sse";

/** Ответ открытого SSE-потока: `apiClient.GET(..., { parseAs: "stream" })` даёт Reader. */
export interface SseStreamResponse {
  data?: unknown;
  response: Response;
}

/** Открывает поток; signal отменяет запрос при переподключении или размонтировании. */
export type SseOpener = (signal: AbortSignal) => Promise<SseStreamResponse>;

/** Повторное подключение: 2 с, 4 с … до минуты; после потери сети — сразу, как она вернётся. */
const RETRY_MIN = 2_000;
const RETRY_MAX = 60_000;

function isStream(value: unknown): value is ReadableStream<Uint8Array> {
  return value instanceof ReadableStream;
}

/**
 * Слушает SSE-поток и сам переподключается: `onEvent` получает каждое событие, `onReconnect` — каждое
 * повторное подключение, потому что события за время разрыва потеряны. Возвращает отписку.
 */
export function listenSse(open: SseOpener, onEvent: (event: SseEvent) => void, onReconnect: () => void): () => void {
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
      const { data, response } = await open(controller.signal);
      if (!response.ok || !isStream(data)) throw new Error(`sse ${response.status}`);
      if (connectedBefore) onReconnect();
      connectedBefore = true;
      delay = RETRY_MIN;
      const reader = data.getReader();
      const decoder = new TextDecoder();
      const parser = new SseParser();
      for (let chunk = await reader.read(); !chunk.done; chunk = await reader.read()) {
        for (const event of parser.push(decoder.decode(chunk.value, { stream: true }))) onEvent(event);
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
  if (typeof window !== "undefined") window.addEventListener("online", online);
  void connect();

  return () => {
    stopped = true;
    clearTimeout(timer);
    controller?.abort();
    if (typeof window !== "undefined") window.removeEventListener("online", online);
  };
}

/** То же, но кадр — JSON-объект с полем `type`; битый кадр пропускается. */
export function listenSseJson<T extends { type: string }>(
  open: SseOpener,
  onFrame: (frame: T) => void,
  onReconnect: () => void,
): () => void {
  return listenSse(
    open,
    (event) => {
      try {
        const parsed: unknown = JSON.parse(event.data);
        if (parsed !== null && typeof parsed === "object" && "type" in parsed && typeof parsed.type === "string") {
          onFrame(parsed as T);
        }
      } catch {
        // Битый кадр не закрывает поток: источник правды — база, поток только ускоряет обновление.
      }
    },
    onReconnect,
  );
}
