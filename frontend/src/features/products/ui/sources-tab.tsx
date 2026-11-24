"use client";

import { useState } from "react";

import { PriceListsTab } from "./price-lists-tab";
import { SuppliersPanel } from "./suppliers-panel";

/** The catalogue's sources in one place: choose a supplier on the left, manage its files on the right. */
export function SourcesTab({
  onUpload,
  onShowProducts,
}: {
  onUpload: () => void;
  onShowProducts: (id: string) => void;
}) {
  const [supplierId, setSupplierId] = useState<string | null>(null);

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[20rem_minmax(0,1fr)]">
      <SuppliersPanel
        selected={supplierId}
        onSelect={setSupplierId}
        onDeleted={(id) => setSupplierId((current) => (current === id ? null : current))}
      />
      <PriceListsTab supplierId={supplierId} onUpload={onUpload} onShowProducts={onShowProducts} />
    </div>
  );
}
