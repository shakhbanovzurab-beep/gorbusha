"use client";

import { useState } from "react";

/** The header checkbox state for the visible rows of a table. */
export function selectionState(allSelected: boolean, someSelected: boolean): boolean | "indeterminate" {
  if (allSelected) return true;
  return someSelected ? "indeterminate" : false;
}

/** Selected table rows keyed by a stable id; shared by the bulk actions of several screens. */
export function useRowSelection<T>(keyOf: (item: T) => string) {
  const [selected, setSelected] = useState<Map<string, T>>(new Map());

  const toggle = (item: T, checked: boolean) => {
    const key = keyOf(item);
    setSelected((current) => {
      const next = new Map(current);
      if (checked) next.set(key, item);
      else next.delete(key);
      return next;
    });
  };

  const toggleAll = (items: T[], checked: boolean) => {
    setSelected(checked ? new Map(items.map((item) => [keyOf(item), item])) : new Map());
  };

  const clear = () => setSelected(new Map());

  return {
    selectedKeys: new Set(selected.keys()),
    selectedItems: [...selected.values()],
    count: selected.size,
    toggle,
    toggleAll,
    clear,
  };
}
