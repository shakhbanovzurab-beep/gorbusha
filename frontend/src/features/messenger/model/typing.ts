/** How long one typing frame keeps «печатает…» on screen; the sender repeats it every 3 s. */
export const TYPING_SHOWN_MS = 5_000;

export function withoutTyping(typing: Record<string, number>, chatId: string): Record<string, number> {
  if (!(chatId in typing)) return typing;
  const { [chatId]: _gone, ...rest } = typing;
  return rest;
}
