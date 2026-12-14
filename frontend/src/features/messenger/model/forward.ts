import { toast } from "sonner";

import { sendContent } from "./send";
import type { GetMessenger, SetMessenger } from "./state";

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
