import type { Message } from "../domain/types";

/** Everything a message's menu, swipe and buttons can do. */
export interface MessageActions {
  reply: (message: Message) => void;
  /** Показать сообщение, на которое отвечают. */
  jump: (messageId: string) => void;
  pin: (message: Message) => void;
  copy: (message: Message) => void;
  forward: (message: Message) => void;
  edit: (message: Message) => void;
  remove: (message: Message) => void;
  select: (message: Message) => void;
  react: (message: Message, emoji: string) => void;
  /** Перезвонить из строки о звонке. */
  callBack: (media: "audio" | "video") => void;
  /** Send a failed message again, or drop it. */
  retry: (message: Message) => void;
  discard: (message: Message) => void;
}

const EDIT_WINDOW_MS = 3_600_000;

/** Telegram lets an author edit a message for one hour. */
export const canEditMessage = (message: Message, now = Date.now()) =>
  message.from === "me" && message.kind === "text" && message.seq !== undefined && now - message.at <= EDIT_WINDOW_MS;

/** Удалить можно только своё; строка о звонке остаётся у обоих. */
export const canDeleteMessage = (message: Message) => message.from === "me" && message.kind !== "call";
