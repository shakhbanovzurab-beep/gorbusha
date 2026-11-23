import { issueTicket } from "../api/messaging-api";

/** The socket's URL on the cabinet's origin: wss behind https. */
export function messagingUrl(href: string): string {
  const url = new URL("/v1/ws/messaging", href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

export interface SocketHandlers {
  frame: (frame: Record<string, unknown>) => void;
  status: (open: boolean) => void;
}

/**
 * The messaging socket: a ticket becomes `hello`, subscriptions are replayed after a reconnect,
 * and a gateway restart or an expired ticket is retried once with a fresh ticket.
 */
export class MessagingSocket {
  private socket: WebSocket | null = null;
  private readonly subscriptions = new Set<string>();
  private accountId: string | null = null;
  private retried = false;
  private closed = false;

  constructor(private readonly handlers: SocketHandlers) {}

  async open(accountId: string | null): Promise<void> {
    this.accountId = accountId;
    try {
      this.connect(await issueTicket());
    } catch {
      this.handlers.status(false);
    }
  }

  subscribe(conversationId: string): void {
    this.subscriptions.add(conversationId);
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.send({ type: "subscribe", conversation_id: conversationId, after_seq: 0 });
    }
  }

  send(frame: Record<string, unknown>): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify(frame));
  }

  close(): void {
    this.closed = true;
    this.socket?.close(1000);
  }

  private connect(ticket: string): void {
    const socket = new WebSocket(messagingUrl(window.location.href));
    socket.onopen = () => {
      this.handlers.status(true);
      socket.send(
        JSON.stringify({
          type: "hello",
          v: 1,
          token: ticket,
          ...(this.accountId ? { account_id: this.accountId } : {}),
        }),
      );
      for (const id of this.subscriptions) {
        socket.send(JSON.stringify({ type: "subscribe", conversation_id: id, after_seq: 0 }));
      }
    };
    socket.onmessage = (event: MessageEvent<string>) => {
      if (typeof event.data !== "string") return;
      try {
        const frame = JSON.parse(event.data) as Record<string, unknown>;
        this.retried = false;
        this.handlers.frame(frame);
      } catch {
        // A malformed frame is the server's bug; the next one may still be useful.
      }
    };
    socket.onclose = (event) => void this.reconnect(event.code);
    this.socket = socket;
  }

  private async reconnect(code: number): Promise<void> {
    this.socket = null;
    this.handlers.status(false);
    if (this.closed || this.retried) return;
    if (code !== 1012 && code !== 1013 && code !== 1011 && code !== 4401) return;
    this.retried = true;
    try {
      this.connect(await issueTicket());
    } catch {
      this.handlers.status(false);
    }
  }
}
