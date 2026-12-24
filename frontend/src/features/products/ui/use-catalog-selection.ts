"use client";

import { useState } from "react";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { positionId } from "../model/catalog-positions";

/** The checkbox selection over the positions currently shown. */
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
        if (checked) next.add(positionId(row));
        else next.delete(positionId(row));
      }
      return next;
    });

  return {
    selected,
    allSelected: visible.length > 0 && visible.every((row) => selected.has(positionId(row))),
    toggle,
    toggleAll,
    clear: () => setSelected(new Set()),
  };
}
