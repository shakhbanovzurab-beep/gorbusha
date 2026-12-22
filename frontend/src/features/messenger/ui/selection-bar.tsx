import { Forward, Trash2, X } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Replaces the composer while messages are selected, like Telegram's multi-select toolbar. */
export function SelectionBar({
  count,
  onCancel,
  onForward,
  onDelete,
}: {
  count: number;
  onCancel: () => void;
  /** null — среди выбранных нечего переслать или есть чужие, которые удалить нельзя. */
  onForward: (() => void) | null;
  onDelete: (() => void) | null;
}) {
  return (
    <div className="border-t bg-background p-3">
      <div className="flex items-center gap-2">
        <Button type="button" variant="ghost" size="icon" onClick={onCancel} aria-label="Отменить выделение">
          <X aria-hidden="true" />
        </Button>
        <span className="font-medium text-sm tabular-nums" role="status">
          Выбрано: {count}
        </span>
        <div className="ms-auto flex items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            disabled={onForward === null}
            onClick={onForward ?? undefined}
            aria-label="Переслать выбранные"
          >
            <Forward aria-hidden="true" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            disabled={onDelete === null}
            onClick={onDelete ?? undefined}
            aria-label="Удалить выбранные"
          >
            <Trash2 aria-hidden="true" />
          </Button>
        </div>
      </div>
    </div>
  );
}
