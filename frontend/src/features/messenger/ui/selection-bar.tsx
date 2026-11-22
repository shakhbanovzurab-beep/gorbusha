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
  onForward: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="border-t bg-background p-3">
      <div className="flex items-center gap-2">
        <Button type="button" variant="ghost" size="icon-sm" onClick={onCancel} aria-label="Отменить выделение">
          <X />
        </Button>
        <span className="font-medium text-sm">Выбрано: {count}</span>
        <div className="ms-auto flex items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            disabled={count === 0}
            onClick={onForward}
            aria-label="Переслать выбранные"
          >
            <Forward />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            disabled={count === 0}
            onClick={onDelete}
            aria-label="Удалить выбранные"
          >
            <Trash2 />
          </Button>
        </div>
      </div>
    </div>
  );
}
