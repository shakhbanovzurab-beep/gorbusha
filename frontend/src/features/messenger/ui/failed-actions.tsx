import type { Message } from "../domain/types";
import type { MessageActions } from "./message-actions";

/** Under a message that did not go: send it again, or drop it. */
export function FailedActions({ message, actions }: { message: Message; actions: MessageActions }) {
  return (
    <div className="mt-1 flex items-center gap-1 text-xs">
      <button
        type="button"
        onClick={() => actions.retry(message)}
        className="rounded-full px-2 py-0.5 font-medium text-primary hover:bg-muted"
      >
        Повторить
      </button>
      <button
        type="button"
        onClick={() => actions.discard(message)}
        className="rounded-full px-2 py-0.5 text-muted-foreground hover:bg-muted"
      >
        Удалить
      </button>
    </div>
  );
}
