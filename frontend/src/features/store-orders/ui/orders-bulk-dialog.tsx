"use client";

import { BulkStatusDialog } from "@/components/bulk-status-dialog";

import type { StoreOrderStatus } from "../domain/order";

const OPTIONS = [
  { value: "delivered", label: "Получен" },
  { value: "cancelled", label: "Отменён" },
];

/** Bulk status change for the shop's selected orders. */
export function StoreOrdersBulkDialog({
  open,
  onOpenChange,
  onApply,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onApply: (status: Exclude<StoreOrderStatus, "draft">) => Promise<boolean>;
}) {
  return (
    <BulkStatusDialog
      open={open}
      title="Изменить статус заказов"
      description="Заказы, для которых переход недоступен, останутся без изменений."
      options={OPTIONS}
      onOpenChange={onOpenChange}
      onApply={(status) => onApply(status as Exclude<StoreOrderStatus, "draft">)}
    />
  );
}
