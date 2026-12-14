import type { MessagingSocket } from "./socket";

// Сокет вкладки, если он открыт: отсюда кадры отправляют модули, которым сам сокет создавать не нужно.
let current: MessagingSocket | null = null;

export function setLiveSocket(socket: MessagingSocket | null): void {
  current = socket;
}

/** Send one frame if the socket is open; false lets the caller fall back to REST. */
export function sendFrame(frame: Record<string, unknown>): boolean {
  return current?.send(frame) ?? false;
}
