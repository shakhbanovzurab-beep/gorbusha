import { Pin, X } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { Message } from "../domain/types";
import { previewOf } from "./format";

/** The pinned-message strip above the conversation, with an unpin control. */
export function PinnedBar({ message, onUnpin }: { message: Message; onUnpin: () => void }) {
  return (
    <div className="flex shrink-0 items-center gap-2 border-b bg-background px-3 py-2 sm:px-4">
      <Pin className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="font-medium text-xs">Закреплённое сообщение</p>
        <p className="truncate text-muted-foreground text-xs">{previewOf(message)}</p>
      </div>
      <Button type="button" variant="ghost" size="icon-sm" onClick={onUnpin} aria-label="Открепить сообщение">
        <X />
      </Button>
    </div>
  );
}
