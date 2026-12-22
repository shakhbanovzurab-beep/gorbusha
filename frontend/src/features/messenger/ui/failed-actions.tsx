import type { Message } from "../domain/types";
import type { MessageActions } from "./message-actions";

const ACTION =
  "min-h-9 rounded-full px-3 transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

/** Under a message that did not go: send it again, or drop it. */
export function FailedActions({ message, actions }: { message: Message; actions: MessageActions }) {
  return (
    <div className="flex items-center text-xs">
      <button type="button" onClick={() => actions.retry(message)} className={`${ACTION} font-medium text-primary`}>
        Повторить
      </button>
      <button type="button" onClick={() => actions.discard(message)} className={`${ACTION} text-muted-foreground`}>
        Удалить
      </button>
    </div>
  );
}
