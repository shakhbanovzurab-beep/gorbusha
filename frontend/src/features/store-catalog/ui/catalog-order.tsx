"use client";

import { useState } from "react";

import { useStoreDraftsStore } from "@/features/store-orders/model/store";
import { OrderDraftSheet } from "@/features/store-orders/ui/order-draft-sheet";

import { ProductsOrderBar } from "./products-order-bar";

/** The live draft strip under the market and the sheet that opens it. */
export function CatalogOrder() {
  const drafts = useStoreDraftsStore((state) => state.drafts);
  const activeDraftId = useStoreDraftsStore((state) => state.activeDraftId);
  const selectDraft = useStoreDraftsStore((state) => state.selectDraft);
  const [open, setOpen] = useState(false);
  const activeDraft = drafts.find((draft) => draft.id === activeDraftId) ?? drafts[0] ?? null;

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
      <OrderDraftSheet key={activeDraft?.id ?? "none"} order={open ? activeDraft : null} onOpenChange={setOpen} />
    </>
  );
}
