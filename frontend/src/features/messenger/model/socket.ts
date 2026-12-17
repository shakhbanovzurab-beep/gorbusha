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
  /** The socket is back after a drop: what happened meanwhile is read from REST. */
  resumed?: () => void;
}

// Сервер закрывает сокет после 75 с без кадров; пульс раз в 25 с держит его открытым.
const HEARTBEAT_MS = 25_000;
const FIRST_RETRY_MS = 1_000;
const LONGEST_RETRY_MS = 30_000;

/** The wait before the next attempt: doubling, capped, with jitter so tabs do not stampede. */
export function retryDelay(attempt: number, random: () => number = Math.random): number {
  const base = Math.min(LONGEST_RETRY_MS, FIRST_RETRY_MS * 2 ** Math.max(0, attempt));
  return Math.round(base / 2 + random() * (base / 2));
}

/**
 * The messaging socket of one account. Every conversation's frames arrive on it without a
 * subscription; a heartbeat keeps it open; any drop that this tab did not ask for is retried
 * with a fresh ticket, sooner when the network or the tab comes back.
 */
export class MessagingSocket {
  private socket: WebSocket | null = null;
  private accountId: string | null = null;
  private closed = false;
  private everOpened = false;
  private attempt = 0;
  private heartbeat: number | null = null;
  private retryTimer: number | null = null;
  private connecting = false;
  private generation = 0;
  private readonly wake = () => this.retryNow();

  constructor(private readonly handlers: SocketHandlers) {}

  async open(accountId: string | null): Promise<void> {
    this.accountId = accountId;
    this.closed = false;
    this.generation += 1;
    this.connecting = false;
    window.addEventListener("online", this.wake);
    document.addEventListener("visibilitychange", this.wake);
    await this.connect();
  }

  send(frame: Record<string, unknown>): boolean {
    if (this.socket?.readyState !== WebSocket.OPEN) return false;
    this.socket.send(JSON.stringify(frame));
    return true;
  }

  close(): void {
    this.closed = true;
    this.generation += 1;
    this.connecting = false;
    window.removeEventListener("online", this.wake);
    document.removeEventListener("visibilitychange", this.wake);
    this.stopTimers();
    this.socket?.close(1000);
    this.socket = null;
  }

  private async connect(): Promise<void> {
    if (this.closed || this.connecting || this.socket !== null) return;
    this.connecting = true;
    const generation = this.generation;
    let ticket: string;
    try {
      ticket = await issueTicket();
    } catch {
      if (this.closed || generation !== this.generation) return;
      this.connecting = false;
      this.handlers.status(false);
      this.schedule();
      return;
    }
    if (this.closed || generation !== this.generation) return;
    const socket = new WebSocket(messagingUrl(window.location.href));
    socket.onopen = () => {
      socket.send(
        JSON.stringify({
          type: "hello",
          v: 1,
          token: ticket,
          ...(this.accountId ? { account_id: this.accountId } : {}),
        }),
      );
    };
    socket.onmessage = (event: MessageEvent<string>) => {
      if (typeof event.data !== "string") return;
      let frame: Record<string, unknown>;
      try {
        frame = JSON.parse(event.data) as Record<string, unknown>;
      } catch {
        // Испорченный кадр — ошибка сервера; следующие кадры ещё полезны.
        return;
      }
      if (frame.type === "hello") this.opened();
      if (frame.type === "pong") return;
      this.handlers.frame(frame);
    };
    socket.onclose = () => {
      if (this.socket !== socket) return;
      this.socket = null;
      this.stopTimers();
      this.handlers.status(false);
      this.schedule();
    };
    this.socket = socket;
    this.connecting = false;
  }

  private opened(): void {
    const resumed = this.everOpened;
    this.everOpened = true;
    this.attempt = 0;
    this.handlers.status(true);
    this.heartbeat = window.setInterval(() => this.send({ type: "ping" }), HEARTBEAT_MS);
    if (resumed) this.handlers.resumed?.();
  }

  private schedule(): void {
    if (this.closed || this.connecting || this.socket !== null || this.retryTimer !== null) return;
    const delay = retryDelay(this.attempt);
    this.attempt += 1;
    this.retryTimer = window.setTimeout(() => {
      this.retryTimer = null;
      void this.connect();
    }, delay);
  }

  private retryNow(): void {
    if (this.closed || this.socket !== null || this.connecting || document.visibilityState === "hidden") return;
    if (this.retryTimer !== null) window.clearTimeout(this.retryTimer);
    this.retryTimer = null;
    void this.connect();
  }

  private stopTimers(): void {
    if (this.heartbeat !== null) window.clearInterval(this.heartbeat);
    this.heartbeat = null;
    if (this.retryTimer !== null) window.clearTimeout(this.retryTimer);
    this.retryTimer = null;
  }
}
