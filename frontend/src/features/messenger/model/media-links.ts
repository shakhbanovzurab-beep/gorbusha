import { attachmentLink } from "../api/messaging-api";
import type { GetMessenger, SetMessenger } from "./state";

/** Ask for a fresh signed link of a message's file and put it on the message; null if none. */
export async function refreshMediaLink(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  messageId: string,
): Promise<string | null> {
  const message = get()
    .chats.find((chat) => chat.id === chatId)
    ?.messages.find((item) => item.id === messageId);
  if (!message?.attachmentId || !("url" in message)) return null;
  const link = await attachmentLink(chatId, messageId, message.attachmentId);
  set((state) => ({
    chats: state.chats.map((chat) =>
      chat.id === chatId
        ? {
            ...chat,
            messages: chat.messages.map((item) => (item.id === messageId ? { ...item, url: link.url } : item)),
          }
        : chat,
    ),
  }));
  return link.url;
}
