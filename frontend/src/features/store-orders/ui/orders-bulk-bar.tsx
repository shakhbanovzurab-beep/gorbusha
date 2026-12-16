"use client";

import { Pencil, Trash2 } from "lucide-react";

import { BulkSelectionBar } from "@/components/bulk-selection-bar";
import { Button } from "@/components/ui/button";

/** Actions for the selected purchase orders above the table. */
export function StoreOrdersBulkBar({
  count,
  pending,
  onStatus,
  onDelete,
  onClear,
}: {
  count: number;
  pending: boolean;
  onStatus: () => void;
  onDelete: () => void;
  onClear: () => void;
}) {
  return (
    <BulkSelectionBar count={count} pending={pending} onClear={onClear}>
      <Button type="button" size="sm" variant="outline" onClick={onStatus} disabled={pending}>
        <Pencil data-icon="inline-start" />
        Изменить статус
      </Button>
      <Button type="button" size="sm" variant="outline" onClick={onDelete} disabled={pending}>
        <Trash2 data-icon="inline-start" />
        Удалить
      </Button>
    </BulkSelectionBar>
  );
}
