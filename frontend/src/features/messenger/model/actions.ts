import { toast } from "sonner";

import {
  currentAccount,
  listConversations,
  listMessages,
  markRead,
  openConversation,
  portalRole,
} from "../api/messaging-api";
import type { Chat } from "../domain/types";
import { handleCallFrame, setCallAccount } from "./call-frames";
import { setCallFrameSender } from "./call-transport";
import { handleFrame } from "./incoming";
import { withConversation } from "./merge";
import { MessagingSocket } from "./socket";
import type { GetMessenger, SetMessenger } from "./state";
import { conversationOf, messageOf } from "./wire";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
let socket: MessagingSocket | null = null;
let starting = false;

function connectedSocket(set: SetMessenger, get: GetMessenger): MessagingSocket {
  socket ??= new MessagingSocket({
    frame: (frame) => {
      if (frame.type === "hello") {
        const accountId = String(frame.account_id ?? "");
        set({ accountId });
        setCallAccount(accountId || null);
        return;
      }
      if (String(frame.type).startsWith("call.")) {
        const conversationId = String(frame.conversation_id ?? "");
        const chat = get().chats.find((item) => item.id === conversationId);
        handleCallFrame(frame, get().accountId, chat?.name);
        return;
      }
      handleFrame(set, get, frame);
    },
    status: (open) => set({ connected: open }),
  });
  setCallFrameSender((frame) => socket?.send(frame));
  return socket;
}

/** Load the list once, open the socket and put the newest conversation on screen. */
export async function initialize(set: SetMessenger, get: GetMessenger): Promise<void> {
  const role = portalRole();
  if (starting) return;
  if (get().status === "ready" && get().role === role) return;
  if (!["idle", "ready", "error"].includes(get().status)) return;
  if (get().role !== null && get().role !== role) {
    socket?.close();
    socket = null;
    set({ chats: [], activeId: "", accountId: null, connected: false, role });
  }
  starting = true;
  set({ status: "loading", role });
  try {
    const [account, page] = await Promise.all([currentAccount(), listConversations()]);
    const chats = page.items.filter((row) => !row.hidden).map(conversationOf);
    set({ chats, status: "ready", activeId: chats[0]?.id ?? "" });
    const client = connectedSocket(set, get);
    await client.open(account.account_id);
    for (const chat of chats) client.subscribe(chat.id);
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
    connectedSocket(set, get).subscribe(chat.id);
    await readChat(set, get, chat.id);
  } catch (error) {
    toast.error("Не удалось открыть чат", { description: String(error) });
  }
}

/** Make a conversation active, subscribe to it, load its history and mark it read. */
export async function readChat(set: SetMessenger, get: GetMessenger, id: string): Promise<void> {
  set((state) => ({
    activeId: id,
    chats: state.chats.map((chat) => (chat.id === id ? { ...chat, unread: 0 } : chat)),
  }));
  connectedSocket(set, get).subscribe(id);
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

/** Re-read the list after a message for a conversation this tab does not know. */
export async function refreshChats(set: SetMessenger): Promise<void> {
  try {
    const [account, page] = await Promise.all([currentAccount(), listConversations()]);
    set((state) => {
      let chats: Chat[] = state.chats;
      for (const row of page.items.filter((item) => !item.hidden)) {
        chats = withConversation(chats, conversationOf(row));
      }
      return { chats };
    });
  } catch {
    // The socket frame is still in the store's log; the next open re-reads the list.
  }
}
