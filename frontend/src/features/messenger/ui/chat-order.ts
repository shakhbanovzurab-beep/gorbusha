import { matchesSearch, searchScore } from "@/lib/search/match";

import type { Chat } from "../domain/types";
import { previewOf } from "./format";

const fieldsOf = (chat: Chat) => [chat.name, chat.lastMessage ? previewOf(chat.lastMessage) : ""];

/** Закреплённые сверху, дальше по времени последнего сообщения; при поиске сначала лучшие совпадения. */
export function visibleChats(chats: readonly Chat[], query: string): Chat[] {
  const term = query.trim();
  const found = term ? chats.filter((chat) => matchesSearch(term, fieldsOf(chat))) : chats;
  const score = new Map(term ? found.map((chat) => [chat.id, searchScore(term, fieldsOf(chat))]) : []);
  return found.toSorted(
    (left, right) =>
      (score.get(right.id) ?? 0) - (score.get(left.id) ?? 0) ||
      Number(right.pinned) - Number(left.pinned) ||
      (right.lastMessage?.at ?? 0) - (left.lastMessage?.at ?? 0),
  );
}
