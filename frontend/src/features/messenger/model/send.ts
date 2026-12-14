import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";

import { sendMessage } from "../api/messaging-api";
import type { Message, MessageContent } from "../domain/types";
import { mergeMessage } from "./merge";
import { requestOf } from "./request";
import type { GetMessenger, SendOptions, SetMessenger } from "./state";
import { hasPendingBytes, revokeAttachmentUrl, uploaded } from "./upload";
import { messageOf, optimisticMessage } from "./wire";

/** Change one message of a chat, found by its client id. */
function patch(set: SetMessenger, chatId: string, clientId: string, change: (message: Message) => Message): void {
  set((state) => ({
    chats: state.chats.map((chat) =>
      chat.id === chatId
        ? { ...chat, messages: chat.messages.map((item) => (item.clientId === clientId ? change(item) : item)) }
        : chat,
    ),
  }));
}

/** Take a message off the screen and let its local preview go. */
function drop(set: SetMessenger, chatId: string, message: Message): void {
  if ("url" in message) revokeAttachmentUrl(message.url);
  set((state) => ({
    chats: state.chats.map((chat) =>
      chat.id === chatId
        ? { ...chat, messages: chat.messages.filter((item) => item.clientId !== message.clientId) }
        : chat,
    ),
  }));
}

/**
 * Upload what still needs it, then send. A failure keeps the bubble, marked failed, with the
 * same client id: «retry» repeats the request and the server returns the message once.
 */
function deliver(set: SetMessenger, chatId: string, message: Message, onFailed?: () => void): void {
  const clientId = message.clientId ?? message.id;
  let shown = 0;
  const progress = (fraction: number) => {
    const percent = Math.round(fraction * 100);
    if (percent === shown) return;
    shown = percent;
    patch(set, chatId, clientId, (item) => ({ ...item, uploadProgress: fraction }));
  };
  const options: SendOptions = { replyTo: message.replyTo, forwardedFrom: message.forwardedFrom };
  void uploaded(message, progress)
    .then((ready) => {
      if ("uploadId" in ready && ready.uploadId) {
        // Байты уже в бакете: повтор отправит ту же загрузку, а не начнёт её заново.
        patch(set, chatId, clientId, (item) => ({ ...item, uploadId: ready.uploadId }) as Message);
      }
      const request = requestOf(ready, clientId, options);
      if (request === null) throw new Error("файл не загружен");
      return sendMessage(chatId, request);
    })
    .then((row) => {
      set((state) => ({ chats: mergeMessage(state.chats, chatId, messageOf(row), state.activeId) }));
    })
    .catch((error: unknown) => {
      if (onFailed) {
        drop(set, chatId, message);
        onFailed();
      } else {
        patch(set, chatId, clientId, (item) => ({ ...item, failed: true, uploading: false }));
      }
      toast.error("Сообщение не отправлено", { description: refusalText(error) });
    });
}

/** Show the bubble at once, then replace it with the stored one. */
export function sendContent(
  set: SetMessenger,
  _get: GetMessenger,
  chatId: string,
  content: MessageContent,
  options: SendOptions = {},
): void {
  const clientId = crypto.randomUUID();
  const uploading = hasPendingBytes(content);
  const message: Message = {
    ...optimisticMessage(content, clientId, clientId, Date.now()),
    replyTo: options.replyTo,
    forwardedFrom: options.forwardedFrom,
    ...(uploading ? { uploading: true, uploadProgress: 0 } : {}),
  };
  if (!uploading && requestOf(content, clientId, options) === null) {
    toast.error("Файл ещё не загружен");
    return;
  }
  set((state) => ({ chats: mergeMessage(state.chats, chatId, message, state.activeId) }));
  deliver(set, chatId, message, options.onFailed);
}

function failedMessage(get: GetMessenger, chatId: string, clientId: string): Message | undefined {
  return get()
    .chats.find((chat) => chat.id === chatId)
    ?.messages.find((item) => item.clientId === clientId && item.failed);
}

/** Send a failed message again; the same client id keeps it one message on the server. */
export function retrySend(set: SetMessenger, get: GetMessenger, chatId: string, clientId: string): void {
  const message = failedMessage(get, chatId, clientId);
  if (!message) return;
  const again: Message = { ...message, failed: false, ...(hasPendingBytes(message) ? { uploading: true } : {}) };
  patch(set, chatId, clientId, () => again);
  deliver(set, chatId, again);
}

/** Forget a failed message. */
export function discardSend(set: SetMessenger, get: GetMessenger, chatId: string, clientId: string): void {
  const message = failedMessage(get, chatId, clientId);
  if (message) drop(set, chatId, message);
}

/** Why a send failed, in the person's words where the platform's code has none. */
function refusalText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "upload_too_large") return "Файл слишком большой для сообщения";
    if (error.code === "conversation_blocked") return "Чат заблокирован";
  }
  if (error instanceof TypeError) return "Нет соединения — нажмите «Повторить»";
  return String(error);
}
