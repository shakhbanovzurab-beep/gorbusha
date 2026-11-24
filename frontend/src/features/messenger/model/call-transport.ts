type Sender = (frame: Record<string, unknown>) => void;

let sender: Sender | null = null;

/** The socket owner installs the sender; the call model never imports the socket itself. */
export function setCallFrameSender(next: Sender | null): void {
  sender = next;
}

export function hasCallTransport(): boolean {
  return sender !== null;
}

export function sendCallFrame(frame: Record<string, unknown>): void {
  sender?.(frame);
}
