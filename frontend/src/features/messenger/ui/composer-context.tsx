import type { LucideIcon } from "lucide-react";
import { Pencil, Reply, X } from "lucide-react";

import type { Message } from "../domain/types";
import { previewOf } from "./format";

function ContextStrip({
  icon: Icon,
  title,
  text,
  cancelLabel,
  onCancel,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
  cancelLabel: string;
  onCancel: () => void;
}) {
  return (
    <div className="mb-2 flex items-center gap-2 rounded-xl border-primary border-s-2 bg-muted/40 ps-3 pe-1">
      <Icon className="size-4 shrink-0 text-primary" aria-hidden="true" />
      <div className="min-w-0 flex-1 py-1.5">
        <p className="truncate font-medium text-xs">{title}</p>
        <p className="truncate text-muted-foreground text-xs">{text}</p>
      </div>
      <button
        type="button"
        onClick={onCancel}
        aria-label={cancelLabel}
        className="flex size-10 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <X className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}

/** The strip above the field, showing what the next message answers. */
export function ReplyStrip({ reply, chatName, onCancel }: { reply: Message; chatName: string; onCancel: () => void }) {
  return (
    <ContextStrip
      icon={Reply}
      title={reply.from === "me" ? "Ответ на своё сообщение" : `Ответ: ${chatName}`}
      text={previewOf(reply)}
      cancelLabel="Отменить ответ"
      onCancel={onCancel}
    />
  );
}

export function EditStrip({ message, onCancel }: { message: Message; onCancel: () => void }) {
  return (
    <ContextStrip
      icon={Pencil}
      title="Изменение сообщения"
      text={previewOf(message)}
      cancelLabel="Отменить изменение"
      onCancel={onCancel}
    />
  );
}
