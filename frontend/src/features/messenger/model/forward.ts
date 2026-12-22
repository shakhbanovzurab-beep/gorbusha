import type { Message, MessageContent } from "../domain/types";
import { sendContent } from "./send";
import { chatOf, type GetMessenger, type SetMessenger } from "./state";

/** Что переслать заново; файл собеседника переслать нечем, пока сервер не умеет копировать вложения. */
function contentToForward(message: Message): MessageContent | null {
  if (message.kind === "text") return { kind: "text", text: message.text };
  if (message.kind === "location") {
    return { kind: "location", lat: message.lat, lon: message.lon, accuracy: message.accuracy };
  }
  return null;
}

export const canForward = (message: Message) => contentToForward(message) !== null;

/** Переслать, что можно; ответ — сколько сообщений поставлено на отправку. */
export function forwardMessages(
  set: SetMessenger,
  get: GetMessenger,
  sourceChatId: string,
  ids: string[],
  targetChatId: string,
): number {
  const source = chatOf(get, sourceChatId);
  if (!source) return 0;
  const selected = new Set(ids);
  let sent = 0;
  for (const message of source.messages) {
    const content = selected.has(message.id) ? contentToForward(message) : null;
    if (content === null) continue;
    const author = message.from === "them" ? source.name : undefined;
    sendContent(set, get, targetChatId, content, { forwardedFrom: message.forwardedFrom ?? author });
    sent += 1;
  }
  return sent;
}
