import { ApiError } from "@/lib/api/errors";

import { retryDelay } from "./socket";

const waiting = new Set<() => void>();
let listening = false;

/** Связь вернулась: всё, что ждало следующей попытки, пробует сейчас. */
export function networkBack(): void {
  const all = [...waiting];
  waiting.clear();
  for (const resume of all) resume();
}

/** Пауза перед повтором: растёт с каждой попыткой и кончается раньше, если сеть вернулась. */
export function beforeRetry(attempt: number): Promise<void> {
  if (!listening) {
    listening = true;
    window.addEventListener("online", networkBack);
  }
  return new Promise((resolve) => {
    const resume = () => {
      window.clearTimeout(timer);
      waiting.delete(resume);
      resolve();
    };
    const timer = window.setTimeout(resume, retryDelay(attempt));
    waiting.add(resume);
  });
}

/** Сбой, после которого то же самое стоит повторить: сети нет, сервер занят или перезапускается. */
export function isTransient(error: unknown): boolean {
  if (error instanceof ApiError) return error.status >= 500 || error.status === 408 || error.status === 429;
  return error instanceof TypeError || (error instanceof Error && error.name === "PartFailedError");
}
