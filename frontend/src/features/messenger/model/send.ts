import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";

import { sendMessage } from "../api/messaging-api";
import type { Message, MessageContent } from "../domain/types";
import { mergeMessage } from "./merge";
import { requestOf } from "./request";
import type { GetMessenger, SendOptions, SetMessenger } from "./state";
import { revokeAttachmentUrl, uploaded } from "./upload";
import { messageOf, optimisticMessage } from "./wire";

/** Show the bubble at once, then replace it with the stored one.

A voice message or a video note shows with its local bytes at once; its upload finishes in
the background and the message is sent then. Everything else is sent as it is.
 */
export function sendContent(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  content: MessageContent,
  options: SendOptions = {},
): void {
  const clientId = crypto.randomUUID();
  const uploading = keepsBytes(content);
  const optimistic: Message = {
    ...optimisticMessage(content, clientId, clientId, Date.now()),
    ...(uploading ? { uploading: true, uploadProgress: 0 } : {}),
  };
  set((state) => ({
    chats: mergeMessage(state.chats, chatId, optimistic, state.activeId),
  }));
  const drop = () => {
    if ("url" in content) revokeAttachmentUrl(content.url);
    set((state) => ({
      chats: state.chats.map((chat) =>
        chat.id === chatId ? { ...chat, messages: chat.messages.filter((item) => item.clientId !== clientId) } : chat,
      ),
    }));
  };
  if (requestOf(content, clientId, options) === null && !uploading) {
    drop();
    toast.error("Файл ещё не загружен");
    return;
  }
  let shown = 0;
  const progress = (fraction: number) => {
    const percent = Math.round(fraction * 100);
    if (percent === shown) return;
    shown = percent;
    set((state) => ({
      chats: state.chats.map((chat) =>
        chat.id === chatId
          ? {
              ...chat,
              messages: chat.messages.map((item) =>
                item.clientId === clientId ? { ...item, uploadProgress: fraction } : item,
              ),
            }
          : chat,
      ),
    }));
  };
  void uploaded(content, progress)
    .then((ready) => {
      const request = requestOf(ready, clientId, options);
      if (request === null) throw new Error("файл не загружен");
      return sendMessage(chatId, request).then((row) => {
        const stored = messageOf(row);
        set((state) => ({
          chats: mergeMessage(state.chats, chatId, stored, state.activeId),
        }));
      });
    })
    .catch((error: unknown) => {
      drop();
      options.onFailed?.();
      toast.error("Сообщение не отправлено", { description: refusalText(error) });
    });
}

/** A recording on screen whose bytes are still uploading. */
function keepsBytes(content: MessageContent): boolean {
  return (content.kind === "audio" || content.kind === "videoNote") && content.pending !== undefined;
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

/** Why a send failed, in the person's words where the platform's code has none. */
function refusalText(error: unknown): string {
  if (error instanceof ApiError && error.code === "upload_too_large") {
    return "Файл слишком большой для сообщения";
  }
  return String(error);
}
