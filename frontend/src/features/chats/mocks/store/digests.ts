import type { ChatDigest } from "../../domain/digest-contract";
import { fail, type Outcome, ok } from "./outcome";
import { demo } from "./state";

/*
 * Дайджесты чатов: читает их тот, кто просил (в демо — сам пользователь); отключение чата стирает их.
 * Карточку одобрения из пунктов делает агент (моки leo), а сюда записывает, какие пункты он взял и какие
 * задачи создал.
 */

export function digestOf(workspaceId: string, chatId: string, digestId: string): Outcome<ChatDigest> {
  const digest = demo().digests.get(digestId);
  if (!digest || digest.chat.id !== chatId || digest.chat.workspace_id !== workspaceId) return fail("digest_not_found");
  return ok(digest);
}

export function eraseDigestsOf(chatId: string) {
  const digests = demo().digests;
  for (const [id, digest] of digests) if (digest.chat.id === chatId) digests.delete(id);
}
