import { memo } from "react";

import { cn } from "cn";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu } from "@/components/ui/context-menu";

import type { MessageStatus } from "../domain/message-status";
import type { MediaItem, Message } from "../domain/types";
import { FailedActions } from "./failed-actions";
import { previewOf } from "./format";
import type { MessageActions } from "./message-actions";
import { MessageBubble } from "./message-bubble";
import { MessageContextMenu } from "./message-context-menu";
import { MessageReactions } from "./message-reactions";
import { useSwipeReply } from "./use-swipe-reply";

interface MessageRowProps {
  message: Message;
  status: MessageStatus | null;
  replied: Message | undefined;
  peerName: string;
  actions: MessageActions;
  pinned: boolean;
  /** null — сообщения сейчас не выбирают. */
  selected: boolean | null;
  highlighted: boolean;
  onOpenMedia: (item: MediaItem) => void;
}

/** Строка в режиме выбора: нажатие в любом месте отмечает сообщение. */
function SelectableRow(props: MessageRowProps & { selected: boolean }) {
  const { message, selected, actions } = props;
  return (
    <div className={cn("relative rounded-2xl", selected && "bg-primary/10")}>
      {/* Ссылки и плееры внутри на время выбора не отвечают. */}
      <div inert>
        <MessageBubble {...props} />
      </div>
      <button
        type="button"
        aria-pressed={selected}
        aria-label={`Выбрать: ${previewOf(message)}`}
        onClick={() => actions.select(message)}
        className="absolute inset-0 rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      />
    </div>
  );
}

/**
 * One message with its reactions, menu and swipe. Обёрнута в memo: квитанция или «печатает…» меняет одну
 * строку, а в ленте их сотни.
 */
export const MessageRow = memo(function MessageRow(props: MessageRowProps) {
  const { message, actions, selected, highlighted } = props;
  const mine = message.from === "me";
  const stored = message.seq !== undefined;
  const swipe = useSwipeReply(stored && message.kind !== "call" ? () => actions.reply(message) : null);
  if (selected !== null) return <SelectableRow {...props} selected={selected} />;

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild disabled={!stored}>
        <div
          className={cn(
            "flex flex-col rounded-2xl transition-colors duration-500",
            mine ? "items-end" : "items-start",
            highlighted && "bg-primary/15",
          )}
        >
          <div {...swipe} className="flex w-full touch-pan-y flex-col">
            <MessageBubble {...props} />
          </div>
          {message.failed ? <FailedActions message={message} actions={actions} /> : null}
          <MessageReactions message={message} mine={mine} onReact={actions.react} />
        </div>
      </ContextMenuTrigger>
      {stored ? <MessageContextMenu message={message} pinned={props.pinned} actions={actions} /> : null}
    </ContextMenu>
  );
});
