import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";

import { type CreateMessageBody, deleteMessages, type MessageRow, sendMessage } from "../api/messaging-api";
import type { Message, MessageContent } from "../domain/types";
import { changeChat, putMessages, removeMessages } from "./merge";
import { beforeRetry, isTransient } from "./network";
import { abandoned, forget, keep } from "./outbox";
import { refreshChat } from "./refresh";
import { requestOf } from "./request";
import { chatOf, type GetMessenger, type SendOptions, type SetMessenger } from "./state";
import { noteRevision } from "./sync";
import { hasPendingBytes, uploaded, withPreview } from "./upload";
import { messageOf, optimisticMessage } from "./wire";

// Сообщения беседы уходят по одному, в том порядке, в каком готовы: сеть их не переставит.
const lanes = new Map<string, Promise<unknown>>();
const cancelled = new Set<string>();
// Загрузка, которой сервер больше не знает: байты ещё у нас, поэтому они уйдут заново.
const LOST_UPLOAD = new Set(["upload_not_found", "upload_closed", "upload_not_claimable"]);

class CancelledError extends Error {}

const clientIdOf = (message: Message) => message.clientId ?? message.id;

/** Change one message of a chat, found by its client id. */
function patch(set: SetMessenger, chatId: string, clientId: string, change: (message: Message) => Message): void {
  set((state) => ({
    chats: changeChat(state.chats, chatId, (chat) => ({
      ...chat,
      messages: chat.messages.map((item) =>
        item.clientId === clientId && item.seq === undefined ? change(item) : item,
      ),
    })),
  }));
}

/** Повторять, пока нет сети; отказ сервера и отмену человека повтор не исправит. */
async function persistently<T>(clientId: string, work: () => Promise<T>): Promise<T> {
  for (let attempt = 0; ; attempt += 1) {
    if (cancelled.has(clientId)) throw new CancelledError();
    try {
      return await work();
    } catch (error) {
      if (!isTransient(error)) throw error;
    }
    await beforeRetry(attempt);
  }
}

/** Встать в очередь беседы; сбой одного сообщения не держит следующие. */
function inLane<T>(chatId: string, work: () => Promise<T>): Promise<T> {
  const turn = (lanes.get(chatId) ?? Promise.resolve()).then(work, work);
  lanes.set(chatId, turn);
  return turn;
}

async function transfer(set: SetMessenger, get: GetMessenger, chatId: string, message: Message): Promise<MessageRow> {
  const clientId = clientIdOf(message);
  let shown = 0;
  const progress = (fraction: number) => {
    const percent = Math.round(fraction * 100);
    if (percent === shown) return;
    shown = percent;
    patch(set, chatId, clientId, (item) => ({ ...item, uploadProgress: fraction }));
  };
  const ready = { ...message, ...(await persistently(clientId, () => uploaded(message, progress))) } as Message;
  if (hasPendingBytes(message)) {
    // Байты уже в бакете: повтор отправит ту же загрузку, а не начнёт её заново.
    patch(set, chatId, clientId, () => ({ ...ready, uploading: false }));
    void keep(get().accountId ?? "", chatId, ready);
  }
  const request: CreateMessageBody | null = requestOf(ready, clientId, message);
  if (request === null) throw new Error("файл не загружен");
  return inLane(chatId, () => persistently(clientId, () => sendMessage(chatId, request)));
}

async function deliver(set: SetMessenger, get: GetMessenger, chatId: string, message: Message): Promise<void> {
  const clientId = clientIdOf(message);
  try {
    const row = await transfer(set, get, chatId, message);
    if (cancelled.has(clientId)) {
      // Отменили, когда запрос уже ушёл: сервер сообщение принял — убираем его и там.
      await deleteMessages(chatId, [row.id], true);
      return;
    }
    set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => putMessages(chat, [messageOf(row)])) }));
    noteRevision(set, get, chatId, row.revision);
    void forget(clientId);
  } catch (error) {
    if (error instanceof CancelledError) return;
    if (error instanceof ApiError && LOST_UPLOAD.has(error.code ?? "") && "pending" in message && message.uploadId) {
      const again = { ...message, uploadId: undefined, uploading: true, uploadProgress: 0 };
      patch(set, chatId, clientId, () => again);
      return deliver(set, get, chatId, again);
    }
    patch(set, chatId, clientId, (item) => ({ ...item, failed: true, uploading: false }));
    toast.error("Сообщение не отправлено", { description: refusalText(error) });
  }
}

/** Show the bubble at once, then replace it with the stored one. */
export function sendContent(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  content: MessageContent,
  options: SendOptions = {},
): void {
  const clientId = crypto.randomUUID();
  const message: Message = {
    ...optimisticMessage(content, clientId, clientId, Date.now()),
    replyTo: options.replyTo,
    forwardedFrom: options.forwardedFrom,
    ...(hasPendingBytes(content) ? { uploading: true, uploadProgress: 0 } : {}),
  };
  set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => putMessages(chat, [message])) }));
  void keep(get().accountId ?? "", chatId, message);
  void deliver(set, get, chatId, message);
}

function unsent(get: GetMessenger, chatId: string, clientId: string): Message | undefined {
  return chatOf(get, chatId)?.messages.find((item) => item.clientId === clientId && item.seq === undefined);
}

/** Send a failed message again; the same client id keeps it one message on the server. */
export function retrySend(set: SetMessenger, get: GetMessenger, chatId: string, clientId: string): void {
  const message = unsent(get, chatId, clientId);
  if (!message?.failed) return;
  const again: Message = { ...message, failed: false, uploading: hasPendingBytes(message) };
  patch(set, chatId, clientId, () => again);
  void deliver(set, get, chatId, again);
}

/** Отменить отправку: ждущее сети сообщение и отклонённое исчезают и с диска. */
export function discardSend(set: SetMessenger, get: GetMessenger, chatId: string, clientId: string): void {
  if (!unsent(get, chatId, clientId)) return;
  cancelled.add(clientId);
  set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => removeMessages(chat, [clientId])) }));
  void forget(clientId);
}

/** Отправить то, что не успели закрытые вкладки этого аккаунта. */
export async function resumeOutbox(set: SetMessenger, get: GetMessenger, accountId: string): Promise<void> {
  const left = await abandoned(accountId);
  const unknown = new Set(left.map((record) => record.chatId).filter((chatId) => !chatOf(get, chatId)));
  await Promise.all(Array.from(unknown, (chatId) => refreshChat(set, get, chatId)));
  for (const { chatId, message } of left) {
    if (!chatOf(get, chatId)) continue;
    const again: Message = { ...withPreview(message), failed: false, uploading: hasPendingBytes(message) };
    set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => putMessages(chat, [again])) }));
    void keep(accountId, chatId, again);
    void deliver(set, get, chatId, again);
  }
}

/** Why a send failed, in the person's words where the platform's code has none. */
function refusalText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "upload_too_large") return "Файл слишком большой для сообщения";
    if (error.code === "conversation_blocked") return "Чат заблокирован";
  }
  return "Нажмите «Повторить» под сообщением";
}
