import type { Chat, Message } from "./types";

/** Путь своего сообщения: часы, одна галочка, две серые, две цветные. */
export type MessageStatus = "failed" | "sending" | "sent" | "delivered" | "read";

/** Состояние своего сообщения по квитанциям собеседника; у чужого сообщения его нет. */
export function messageStatus(
  message: Message,
  receipts: Pick<Chat, "peerReadSeq" | "peerDeliveredSeq">,
): MessageStatus | null {
  if (message.from !== "me") return null;
  if (message.failed) return "failed";
  if (message.seq === undefined) return "sending";
  if (message.seq <= receipts.peerReadSeq) return "read";
  if (message.seq <= receipts.peerDeliveredSeq) return "delivered";
  return "sent";
}
