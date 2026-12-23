"use client";

import { useState } from "react";

import { Send, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { ConfirmDestructive } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { integer, itemsLabel, money } from "@/features/store-portal/domain/format";
import { ApiError } from "@/lib/api/errors";
import { pluralizeRu } from "@/lib/plural";

import { type StoreOrder, storeOrderTotal, storeOrderUnits } from "../domain/order";
import { useStoreDraftsStore } from "../model/store";

/** The draft's live totals and the actions that finish or clear it. */
export function DraftSheetFooter({
  order,
  supplierNames,
  onClose,
}: {
  order: StoreOrder;
  supplierNames: string[];
  onClose: () => void;
}) {
  const sendDraft = useStoreDraftsStore((state) => state.sendDraft);
  const removeItems = useStoreDraftsStore((state) => state.removeItems);
  const [clearing, setClearing] = useState(false);

  const send = () => {
    void sendDraft(order.id)
      .then((created) => {
        if (created === 0) return;
        toast.success(created > 1 ? `Заказ разделён на ${created} заказа поставщикам` : "Заказ отправлен поставщику");
        onClose();
      })
      .catch((error: unknown) => {
        const api = error instanceof ApiError ? error : null;
        if (api?.code === "stock_unavailable" || api?.code === "listing_not_found") {
          toast.error("Товара уже нет в наличии", {
            description: "Удалите недоступную позицию из черновика и отправьте заказ снова.",
          });
          return;
        }
        if (api?.code === "price_changed") {
          toast.error("Цена изменилась", {
            description: "Обновите каталог, удалите старую позицию и добавьте её снова.",
          });
          return;
        }
        toast.error("Не удалось отправить заказ", { description: String(error) });
      });
  };

  return (
    <>
      <div className="border-t bg-background p-4">
        <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
          <div>
            <p className="text-muted-foreground text-xs">
              {itemsLabel(order.items.length)} · {integer(storeOrderUnits(order))} шт.
            </p>
            <p className="font-semibold text-2xl tracking-tight tabular-nums">{money(storeOrderTotal(order))}</p>
          </div>
          <p className="text-muted-foreground text-xs">
            {supplierNames.length > 1
              ? `При отправке будет создано ${supplierNames.length} ${pluralizeRu(supplierNames.length, ["заказ", "заказа", "заказов"])} — по одному на поставщика.`
              : "Заказ уйдёт одному поставщику."}
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button
            type="button"
            variant="outline"
            className="text-destructive hover:text-destructive"
            onClick={() => setClearing(true)}
            disabled={order.items.length === 0}
          >
            <Trash2 />
            Очистить
          </Button>
          <Button type="button" onClick={send} disabled={order.items.length === 0}>
            <Send />
            Отправить поставщикам
          </Button>
        </div>
      </div>

      <ConfirmDestructive
        open={clearing}
        title="Очистить заказ?"
        description="Все позиции будут удалены из черновика. Каталог и цены не изменятся."
        confirmLabel="Очистить"
        onCancel={() => setClearing(false)}
        onConfirm={() => {
          void removeItems(
            order.id,
            order.items.map((item) => item.id),
          )
            .then(() => {
              setClearing(false);
              onClose();
              toast.success("Черновик очищен");
            })
            .catch((error: unknown) => toast.error("Не удалось очистить черновик", { description: String(error) }));
        }}
      />
    </>
  );
}
