import type { Chat, Message } from "../domain/types";
import { changeChat, newestSeq, putMessages, removeMessages } from "./merge";
import { readUpTo } from "./reading";
import { refreshChat } from "./refresh";
import type { GetMessenger, SetMessenger } from "./state";
import { noteRevision } from "./sync";
import { TYPING_SHOWN_MS, withoutTyping } from "./typing";
import { type SocketMessage, socketMessageOf } from "./wire";

type Frame = Record<string, unknown>;
// «Печатает» и само сообщение идут разными путями и могут поменяться местами: сразу после сообщения оно устарело.
const TYPING_LATE_MS = 1_500;
const arrivedAt = new Map<string, number>();

type Handler = (set: SetMessenger, get: GetMessenger, frame: Frame, chatId: string) => void;

/** Новое чужое сообщение прибавляет непрочитанное; правка и реакция на старое — нет. */
export function received(chat: Chat, message: Message): Chat {
  const fresh = message.from === "them" && message.seq !== undefined && message.seq > newestSeq(chat);
  const next = putMessages(chat, [message]);
  return fresh && (message.seq ?? 0) > chat.readSeq ? { ...next, unread: chat.unread + 1 } : next;
}

const onMessage: Handler = (set, get, frame, chatId) => {
  const row = frame.message as SocketMessage | undefined;
  if (!row) return;
  const message = socketMessageOf(row, get());
  if (message.from === "them" && frame.type === "message") {
    arrivedAt.set(chatId, Date.now());
    set((state) => ({ typingUntil: withoutTyping(state.typingUntil, chatId) }));
  }
  if (!get().chats.some((chat) => chat.id === chatId)) {
    void refreshChat(set, get, chatId);
    return;
  }
  set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => received(chat, message)) }));
  noteRevision(set, get, chatId, Number(row.revision));
};

const onDeleted: Handler = (set, get, frame, chatId) => {
  const ids = Array.isArray(frame.ids) ? frame.ids.map(String) : [];
  set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => removeMessages(chat, ids)) }));
  noteRevision(set, get, chatId, Number(frame.revision));
  const chat = get().chats.find((item) => item.id === chatId);
  // История не загружена: новую последнюю строку и счётчик знает только сервер.
  if (chat && !chat.loaded) void refreshChat(set, get, chatId);
};

const onRead: Handler = (set, get, frame, chatId) => {
  const seq = Number(frame.seq ?? 0);
  if (String(frame.account_id ?? "") === get().accountId) {
    set((state) => ({ chats: readUpTo(state.chats, chatId, seq) }));
    return;
  }
  set((state) => ({
    chats: changeChat(state.chats, chatId, (chat) => ({
      ...chat,
      peerReadSeq: Math.max(chat.peerReadSeq, seq),
      peerDeliveredSeq: Math.max(chat.peerDeliveredSeq, seq),
    })),
  }));
};

const onDelivered: Handler = (set, get, frame, chatId) => {
  if (String(frame.account_id ?? "") === get().accountId) return;
  const seq = Number(frame.seq ?? 0);
  set((state) => ({
    chats: changeChat(state.chats, chatId, (chat) =>
      seq > chat.peerDeliveredSeq ? { ...chat, peerDeliveredSeq: seq } : chat,
    ),
  }));
};

const onTyping: Handler = (set, get, frame, chatId) => {
  if (String(frame.account_id ?? "") === get().accountId) return;
  if (Date.now() - (arrivedAt.get(chatId) ?? 0) < TYPING_LATE_MS) return;
  set((state) => ({ typingUntil: { ...state.typingUntil, [chatId]: Date.now() + TYPING_SHOWN_MS } }));
};

const onPresence: Handler = (set, _get, frame) => {
  const accountId = String(frame.account_id ?? "");
  const online = Boolean(frame.online);
  set((state) => {
    const chat = state.chats.find((item) => item.accountId === accountId);
    if (!chat || chat.online === online) return state;
    return { chats: changeChat(state.chats, chat.id, (item) => ({ ...item, online })) };
  });
};

const onPinned: Handler = (set, _get, frame, chatId) => {
  const pinnedMessageIds = Array.isArray(frame.pinned_message_ids) ? frame.pinned_message_ids.map(String) : [];
  set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => ({ ...chat, pinnedMessageIds })) }));
};

const HANDLERS: Readonly<Record<string, Handler>> = {
  message: onMessage,
  "message.updated": onMessage,
  "message.deleted": onDeleted,
  read: onRead,
  delivered: onDelivered,
  typing: onTyping,
  presence: onPresence,
  "conversation.pinned": onPinned,
  "conversation.changed": (set, get, _frame, chatId) => void refreshChat(set, get, chatId),
};

/** Apply one socket frame to the list; REST remains the source of truth on any gap. */
export function handleFrame(set: SetMessenger, get: GetMessenger, frame: Frame): void {
  HANDLERS[String(frame.type)]?.(set, get, frame, String(frame.conversation_id ?? ""));
}
