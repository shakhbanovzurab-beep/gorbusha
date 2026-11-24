"use client";

import { useState } from "react";

import { PriceListsTab } from "./price-lists-tab";
import { SupplierFilterBar } from "./supplier-filter-bar";

/** The catalogue's sources in one place: supplier chips filter the price lists below them. */
export function SourcesTab({
  onUpload,
  onShowProducts,
}: {
  onUpload: () => void;
  onShowProducts: (id: string) => void;
}) {
  const [supplierId, setSupplierId] = useState<string | null>(null);

  return (
    <div className="flex flex-col gap-4">
      <SupplierFilterBar
        selected={supplierId}
        onSelect={setSupplierId}
        onDeleted={(id) => setSupplierId((current) => (current === id ? null : current))}
        onUpload={onUpload}
      />
      <PriceListsTab supplierId={supplierId} onUpload={onUpload} onShowProducts={onShowProducts} />
    </div>
  );
}
