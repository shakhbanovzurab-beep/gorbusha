import { Reply, X } from "lucide-react";

import type { Message } from "../domain/types";
import { previewOf } from "./format";

/** The reply strip above the composer, showing what the next message answers. */
export function ComposerReply({
  reply,
  chatName,
  onCancel,
}: {
  reply: Message;
  chatName: string;
  onCancel: () => void;
}) {
  return (
    <div className="mb-2 flex items-center gap-2 rounded-xl border-primary border-s-2 bg-muted/40 px-3 py-1.5">
      <Reply className="size-4 shrink-0 text-primary" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="font-medium text-xs">Ответ на сообщение {reply.from === "me" ? "себе" : `«${chatName}»`}</p>
        <p className="truncate text-muted-foreground text-xs">{previewOf(reply).replace(/^Вы: /, "")}</p>
      </div>
      <button
        type="button"
        onClick={onCancel}
        aria-label="Отменить ответ"
        className="flex size-7 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        <X className="size-4" />
      </button>
    </div>
  );
}
