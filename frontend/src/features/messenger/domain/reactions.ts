import type { Message } from "./types";

/** Реакции сообщения с их числом; снятые (ноль) не показываются. */
export function reactionsOf(message: Message): [emoji: string, count: number][] {
  return Object.entries(message.reactions ?? {}).filter(([, count]) => count > 0);
}

/** Есть ли что показать: с реакцией оболочку получает и сообщение, которое рисуется без неё. */
export const hasReactions = (message: Message) => reactionsOf(message).length > 0;
