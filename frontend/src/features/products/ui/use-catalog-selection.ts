"use client";

import { useState } from "react";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";

/** The checkbox selection over the rows currently shown. */
export function useCatalogSelection(visible: CatalogRow[]) {
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const toggle = (key: string, checked: boolean) =>
    setSelected((previous) => {
      const next = new Set(previous);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });

  const toggleAll = (checked: boolean) =>
    setSelected((previous) => {
      const next = new Set(previous);
      for (const row of visible) {
        if (checked) next.add(row.product.key);
        else next.delete(row.product.key);
      }
      return next;
    });

  return {
    selected,
    allSelected: visible.length > 0 && visible.every((row) => selected.has(row.product.key)),
    toggle,
    toggleAll,
    clear: () => setSelected(new Set()),
  };
}
