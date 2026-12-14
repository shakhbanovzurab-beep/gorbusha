import { transcribeMessage } from "../api/messaging-api";
import type { GetMessenger, SetMessenger } from "./state";

/** Ask for a recording's text and put it on the message; the other side gets it by the socket. */
export async function transcribe(
  set: SetMessenger,
  _get: GetMessenger,
  chatId: string,
  messageId: string,
): Promise<string> {
  const { text } = await transcribeMessage(chatId, messageId);
  set((state) => ({
    chats: state.chats.map((chat) =>
      chat.id === chatId
        ? {
            ...chat,
            messages: chat.messages.map((item) =>
              item.id === messageId && (item.kind === "audio" || item.kind === "videoNote")
                ? { ...item, transcript: text }
                : item,
            ),
          }
        : chat,
    ),
  }));
  return text;
}
