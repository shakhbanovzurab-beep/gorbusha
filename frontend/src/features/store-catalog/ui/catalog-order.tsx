"use client";

import { useMemo, useState } from "react";

import { useStoreOrdersStore } from "@/features/store-orders/model/store";
import { OrderDraftSheet } from "@/features/store-orders/ui/order-draft-sheet";

import { ProductsOrderBar } from "./products-order-bar";

/** The live draft strip under the market and the sheet that opens it. */
export function CatalogOrder() {
  const orders = useStoreOrdersStore((state) => state.orders);
  const activeDraftId = useStoreOrdersStore((state) => state.activeDraftId);
  const selectDraft = useStoreOrdersStore((state) => state.selectDraft);
  const [open, setOpen] = useState(false);
  const activeDraft = useMemo(
    () =>
      orders.find((order) => order.id === activeDraftId && order.status === "draft") ??
      orders.find((order) => order.status === "draft") ??
      null,
    [orders, activeDraftId]
  );


  return (
    <>
      <ProductsOrderBar
        order={activeDraft}
        onOpen={() => {
          if (!activeDraft) return;
          selectDraft(activeDraft.id);
          setOpen(true);
        }}
      />
      <OrderDraftSheet
        key={activeDraft?.id ?? "none"}
        order={open ? activeDraft : null}
        onOpenChange={setOpen}
      />
    </>
  );
}
