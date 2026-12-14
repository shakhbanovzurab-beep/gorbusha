import { toast } from "sonner";

import {
  currentAccount,
  listConversations,
  listMessages,
  listPinned,
  markRead,
  openConversation,
  portalRole,
} from "../api/messaging-api";
import type { Chat, Message } from "../domain/types";
import { closeSocket, connectedSocket } from "./connection";
import { mergeHistory, withConversation } from "./merge";
import { refreshChats } from "./refresh";
import type { GetMessenger, SetMessenger } from "./state";
import { conversationOf, messageOf } from "./wire";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
let starting = false;

const live = (set: SetMessenger, get: GetMessenger) => connectedSocket(set, get, () => refreshChats(set));

/** Load the list once, open the socket and put the newest conversation on screen. */
export async function initialize(set: SetMessenger, get: GetMessenger): Promise<void> {
  const role = portalRole();
  if (starting) return;
  if (get().status === "ready" && get().role === role) return;
  if (!["idle", "ready", "error"].includes(get().status)) return;
  if (get().role !== null && get().role !== role) {
    closeSocket();
    set({ chats: [], activeId: "", accountId: null, connected: false, role });
  }
  starting = true;
  set({ status: "loading", role });
  try {
    const [account, page] = await Promise.all([currentAccount(), listConversations()]);
    const chats = page.items.filter((row) => !row.hidden).map(conversationOf);
    set({ chats, status: "ready", activeId: chats[0]?.id ?? "" });
    await live(set, get).open(account.account_id);
    if (chats[0]) await readChat(set, get, chats[0].id);
  } catch (error) {
    set({ status: "error" });
    toast.error("Не удалось загрузить сообщения", { description: String(error) });
  } finally {
    starting = false;
  }
}

/** Select a known conversation, or open one with the counterpart named in `?chat=`. */
export async function ensureConversation(set: SetMessenger, get: GetMessenger, requested: string): Promise<void> {
  if (get().chats.some((chat) => chat.id === requested)) {
    await readChat(set, get, requested);
    return;
  }
  if (!UUID.test(requested)) return;
  try {
    const row = await openConversation(requested);
    const chat = conversationOf(row);
    set((state) => ({ chats: withConversation(state.chats, chat) }));
    await readChat(set, get, chat.id);
  } catch (error) {
    toast.error("Не удалось открыть чат", { description: String(error) });
  }
}

/** Make a conversation active, load its history and mark it read. */
export async function readChat(set: SetMessenger, get: GetMessenger, id: string): Promise<void> {
  set((state) => ({
    activeId: id,
    chats: state.chats.map((chat) => (chat.id === id ? { ...chat, unread: 0 } : chat)),
  }));
  try {
    const page = await listMessages(id, { limit: 50 });
    const messages = page.items.map(messageOf);
    set((state) => ({
      chats: state.chats.map((chat) =>
        chat.id === id ? { ...chat, messages, lastMessage: messages.at(-1) ?? chat.lastMessage } : chat,
      ),
    }));
    const last = messages.at(-1);
    if (last?.seq) {
      await markRead(id, last.seq);
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === id
            ? {
                ...chat,
                messages: chat.messages.map((message) =>
                  message.from === "me" && (message.seq ?? 0) <= (last.seq ?? 0) ? { ...message, read: true } : message,
                ),
              }
            : chat,
        ),
      }));
    }
  } catch (error) {
    toast.error("Не удалось загрузить переписку", { description: String(error) });
  }
}

/** Make sure a pinned message's part of the history is loaded, without losing the current page. */
export async function focusMessage(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  message: Message,
): Promise<void> {
  const chat = get().chats.find((item) => item.id === chatId);
  if (!chat || message.seq === undefined || chat.messages.some((item) => item.id === message.id)) return;
  const [older, newer] = await Promise.all([
    listMessages(chatId, { beforeSeq: message.seq + 1, limit: 50 }),
    listMessages(chatId, { afterSeq: message.seq, limit: 50 }),
  ]);
  const loaded = [...older.items, ...newer.items].map(messageOf);
  set((state) => ({
    chats: state.chats.map((item) => (item.id === chatId ? (mergeHistory([item], chatId, loaded)[0] ?? item) : item)),
  }));
}

/** Load the pinned messages for the strip, including pins outside the loaded history. */
export async function loadPinned(set: SetMessenger, get: GetMessenger, chatId: string): Promise<void> {
  try {
    const rows = await listPinned(chatId);
    const pinnedMessages = rows.map(messageOf);
    set((state) => ({
      chats: state.chats.map((chat) => (chat.id === chatId ? { ...chat, pinnedMessages } : chat)),
    }));
  } catch {
    // The history still shows what it has; the strip appears on the next open.
  }
}
