import { listConversations } from "../api/messaging-api";
import type { Chat } from "../domain/types";
import { withConversation } from "./merge";
import type { SetMessenger } from "./state";
import { conversationOf } from "./wire";

/** Re-read the list after a message for a conversation this tab does not know. */
export async function refreshChats(set: SetMessenger): Promise<void> {
  try {
    const page = await listConversations();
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
