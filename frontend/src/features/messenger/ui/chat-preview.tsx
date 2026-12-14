import { useIsTyping } from "./use-is-typing";

/** The list's second line: the last message, or «печатает…» while the other side types. */
export function ChatPreview({ chatId, text }: { chatId: string; text: string }) {
  const typing = useIsTyping(chatId);
  if (typing) return <span className="truncate text-primary text-xs">печатает…</span>;
  return <span className="truncate text-muted-foreground text-xs">{text}</span>;
}
