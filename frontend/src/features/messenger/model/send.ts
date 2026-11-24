import { toast } from "sonner";

import { sendMessage } from "../api/messaging-api";
import type { MessageContent } from "../domain/types";
import { mergeMessage } from "./merge";
import { requestOf } from "./request";
import type { GetMessenger, SendOptions, SetMessenger } from "./state";
import { revokeAttachmentUrl } from "./upload";
import { messageOf, optimisticMessage } from "./wire";

/** Show the bubble at once, then replace it with the stored one. */
export function sendContent(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  content: MessageContent,
  options: SendOptions = {},
): void {
  const clientId = crypto.randomUUID();
  const optimistic = optimisticMessage(content, clientId, clientId, Date.now());
  set((state) => ({
    chats: mergeMessage(state.chats, chatId, optimistic, state.activeId),
  }));
  const request = requestOf(content, clientId, options);
  if (request === null) {
    if ("url" in content) revokeAttachmentUrl(content.url);
    set((state) => ({
      chats: state.chats.map((chat) =>
        chat.id === chatId ? { ...chat, messages: chat.messages.filter((item) => item.id !== optimistic.id) } : chat,
      ),
    }));
    toast.error("Файл ещё не загружен");
    return;
  }
  void sendMessage(chatId, request)
    .then((row) => {
      const stored = messageOf(row);
      set((state) => ({
        chats: mergeMessage(state.chats, chatId, stored, state.activeId),
      }));
    })
    .catch((error: unknown) => {
      if ("url" in content) revokeAttachmentUrl(content.url);
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === chatId
            ? {
                ...chat,
                messages: chat.messages.filter((item) => item.clientId !== clientId),
              }
            : chat,
        ),
      }));
      toast.error("Сообщение не отправлено", { description: String(error) });
    });
}

/** Forward what can be re-sent without the other side's bytes: text and a location. */
export function forwardContent(
  set: SetMessenger,
  get: GetMessenger,
  sourceChatId: string,
  ids: string[],
  targetChatId: string,
): void {
  const source = get().chats.find((chat) => chat.id === sourceChatId);
  if (!source) return;
  const selected = new Set(ids);
  const originals = source.messages.filter((message) => selected.has(message.id));
  let sent = 0;
  for (const message of originals) {
    const forwardedFrom = message.forwardedFrom ?? source.name;
    if (message.kind === "call") continue;
    if (message.kind === "text") {
      sendContent(set, get, targetChatId, { kind: "text", text: message.text }, { forwardedFrom });
      sent += 1;
    } else if (message.kind === "location") {
      sendContent(
        set,
        get,
        targetChatId,
        { kind: "location", lat: message.lat, lon: message.lon, accuracy: message.accuracy },
        { forwardedFrom },
      );
      sent += 1;
    } else if (message.uploadId) {
      sendContent(set, get, targetChatId, message, { forwardedFrom });
      sent += 1;
    }
  }
  if (sent < originals.length) toast.error("Файлы без загрузки переслать нельзя");
}
