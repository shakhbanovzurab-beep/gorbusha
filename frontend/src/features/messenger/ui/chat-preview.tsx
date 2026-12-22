import { messageStatus } from "../domain/message-status";
import type { Chat } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { DeliveryMark } from "./delivery-mark";
import { previewOf } from "./format";
import { useIsTyping } from "./use-is-typing";

/** The list's second line: «печатает…», a draft, or the last message with its ticks. */
export function ChatPreview({ chat, active }: { chat: Chat; active: boolean }) {
  const typing = useIsTyping(chat.id);
  const draft = useMessengerStore((state) => state.drafts[chat.id]);
  const last = chat.lastMessage;
  if (typing) return <span className="truncate text-primary text-xs">печатает…</span>;
  if (draft && !active) {
    return (
      <span className="truncate text-muted-foreground text-xs">
        <span className="text-destructive">Черновик: </span>
        {draft}
      </span>
    );
  }
  if (!last) return <span className="truncate text-muted-foreground text-xs">Сообщений пока нет</span>;
  const status = last.kind === "call" ? null : messageStatus(last, chat);
  return (
    <span className="flex min-w-0 items-center gap-1 text-muted-foreground text-xs">
      {status ? <DeliveryMark status={status} /> : null}
      <span className="truncate">{previewOf(last)}</span>
    </span>
  );
}
