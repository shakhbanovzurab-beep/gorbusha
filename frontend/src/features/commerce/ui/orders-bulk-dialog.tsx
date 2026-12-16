"use client";

import { BulkStatusDialog } from "@/components/bulk-status-dialog";

import type { OrderStatus } from "../domain/orders";

const OPTIONS = [
  { value: "processing", label: "Подтверждён" },
  { value: "packed", label: "Собирается" },
  { value: "shipped", label: "В пути" },
  { value: "delivered", label: "Получен" },
  { value: "cancelled", label: "Отменён" },
];

/** Bulk status change for the supplier's selected incoming orders. */
export function OrdersBulkDialog({
  open,
  onOpenChange,
  onApply,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onApply: (status: OrderStatus) => Promise<boolean>;
}) {
  return (
    <BulkStatusDialog
      open={open}
      title="Изменить статус заказов"
      description="Заказы, для которых переход недоступен, останутся без изменений."
      options={OPTIONS}
      onOpenChange={onOpenChange}
      onApply={(status) => onApply(status as OrderStatus)}
    />
  );
}
