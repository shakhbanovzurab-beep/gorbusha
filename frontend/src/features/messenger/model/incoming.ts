import type { GetMessenger, SetMessenger } from "./state";
import { markMessagesRead, mergeMessage, removeMessages, setPinned, setPresence } from "./merge";
import type { SocketMessage } from "./wire";
import { socketMessageOf } from "./wire";
import { refreshChats } from "./actions";

/** Apply one socket frame to the list; REST remains the source of truth on any gap. */
export function handleFrame(set: SetMessenger, get: GetMessenger, frame: Record<string, unknown>): void {
  if (frame.type === "message" || frame.type === "message.updated") {
    const row = frame.message as SocketMessage | undefined;
    const conversationId = String(frame.conversation_id ?? "");
    if (!row || !conversationId) return;
    if (!get().chats.some((chat) => chat.id === conversationId)) {
      void refreshChats(set);
      return;
    }
    const message = socketMessageOf(row, get().accountId);
    set((state) => ({
      chats: mergeMessage(state.chats, conversationId, message, state.activeId),
    }));
    return;
  }
  if (frame.type === "message.deleted") {
    const ids = Array.isArray(frame.ids) ? frame.ids.map(String) : [];
    const conversationId = String(frame.conversation_id ?? "");
    set((state) => ({ chats: removeMessages(state.chats, conversationId, ids) }));
    return;
  }
  if (frame.type === "read") {
    if (String(frame.account_id ?? "") === get().accountId) return;
    const conversationId = String(frame.conversation_id ?? "");
    const seq = Number(frame.seq ?? 0);
    set((state) => ({ chats: markMessagesRead(state.chats, conversationId, seq) }));
    return;
  }
  if (frame.type === "presence") {
    const accountId = String(frame.account_id ?? "");
    set((state) => ({ chats: setPresence(state.chats, accountId, Boolean(frame.online)) }));
    return;
  }
  if (frame.type === "conversation.pinned") {
    const conversationId = String(frame.conversation_id ?? "");
    const pinned = Array.isArray(frame.pinned_message_ids)
      ? frame.pinned_message_ids.map(String)
      : frame.pinned_message_id
        ? [String(frame.pinned_message_id)]
        : [];
    set((state) => ({ chats: setPinned(state.chats, conversationId, pinned) }));
  }
}
