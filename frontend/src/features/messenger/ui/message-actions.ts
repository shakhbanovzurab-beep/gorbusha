import type { Message } from "../domain/types";

/** Everything a message's context menu can do. */
export interface MessageActions {
  reply: (message: Message) => void;
  pin: (message: Message) => void;
  copy: (message: Message) => void;
  forward: (message: Message) => void;
  edit: (message: Message) => void;
  remove: (message: Message) => void;
  select: (message: Message) => void;
  react: (message: Message, emoji: string) => void;
  /** Send a failed message again, or drop it. */
  retry: (message: Message) => void;
  discard: (message: Message) => void;
}

/** Telegram lets an author edit a message for one hour. */
export const canEditMessage = (message: Message, now = Date.now()) =>
  message.from === "me" && message.kind === "text" && now - message.at <= 3_600_000;
