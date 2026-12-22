import { listConversations } from "../api/messaging-api";

type Send = (frame: Record<string, unknown>) => boolean;

// Пачка сообщений подряд — одна квитанция: собеседнику важен только последний номер.
const GATHER_MS = 300;

/**
 * Квитанции «доставлено»: сообщение дошло до устройства, даже если переписка не открыта. Прочтение говорит
 * лента, когда сообщение действительно на экране.
 */
export class Deliveries {
  private readonly newest = new Map<string, number>();
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly send: Send) {}

  arrived(chatId: string, seq: number): void {
    if (!Number.isFinite(seq) || seq <= (this.newest.get(chatId) ?? 0)) return;
    this.newest.set(chatId, seq);
    this.timer ??= setTimeout(() => this.tell(), GATHER_MS);
  }

  /** После подключения: то, что пришло, пока устройство было без связи. */
  async catchUp(): Promise<void> {
    const page = await listConversations();
    for (const row of page.items) {
      const last = row.last_message;
      if (last && !last.from_me && last.seq > row.delivered_seq) this.arrived(row.id, last.seq);
    }
  }

  stop(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }

  private tell(): void {
    this.timer = null;
    // Не ушло — сокет переподключается, и catchUp скажет о доставке сам.
    for (const [chatId, seq] of this.newest) this.send({ type: "delivered", conversation_id: chatId, seq });
    this.newest.clear();
  }
}
