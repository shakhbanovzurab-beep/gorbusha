export type CallFrame = Record<string, unknown> & { type: string; call_id: string };

// Обрыв сокета посреди звонка: адреса и ответ ждут его возвращения. Больше этого за полминуты не набирается.
const LONGEST_QUEUE = 200;
const CLOSING = new Set(["call.end", "call.decline"]);

let send: ((frame: CallFrame) => boolean) | null = null;
let queue: CallFrame[] = [];

/** Одна вкладка — одно устройство звонка: по этому номеру сервер отличает её от других. */
export const DEVICE = crypto.randomUUID();

/** The socket owner installs the sender; the call model never imports the socket itself. */
export function setCallSender(next: typeof send): void {
  send = next;
  if (next === null) queue = [];
}

export const hasCallTransport = () => send !== null;

/** Отправить кадр сейчас или, если сокет переподключается, сразу после него. */
export function sendCallFrame(frame: CallFrame): void {
  const full = { ...frame, device: DEVICE };
  if (queue.length === 0 && send?.(full)) return;
  // Перезапуск связи нужен только последний: прежние к возвращению сокета уже устарели.
  if (frame.type === "call.restart") queue = queue.filter((item) => item.type !== "call.restart");
  if (send !== null && queue.length < LONGEST_QUEUE) queue.push(full);
}

/** Сокет вернулся: отправить накопленное в том же порядке. */
export function flushCallFrames(): void {
  const waiting = queue;
  queue = [];
  for (const [index, frame] of waiting.entries()) {
    if (send?.(frame)) continue;
    queue = waiting.slice(index);
    return;
  }
}

/** Звонок окончен: из накопленного серверу нужно только это известие. */
export function dropCallFrames(callId: string): void {
  queue = queue.filter((frame) => frame.call_id !== callId || CLOSING.has(frame.type));
}
