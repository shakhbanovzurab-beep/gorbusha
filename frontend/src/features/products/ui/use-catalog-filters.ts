"use client";

import { useEffect, useMemo, useState } from "react";

import {
  type CatalogFilters,
  type CatalogRow,
  type CatalogSort,
  EMPTY_FILTERS,
  filterRows,
  sortRows,
} from "@/features/prices/domain/catalog-view";
import { useSearchParams } from "@/lib/navigation";

import { useViewsStore } from "../model/views-store";

const PAGE_SIZE = 100;

/**
 * Filters, sorting, saved views and the growing page of rows the catalogue shows. The caller remounts the
 * catalogue when the person jumps to a price list, so the initial filter is the focused price list.
 */
export function useCatalogFilters(rows: CatalogRow[], focusListId: string | null) {
  const requested = useSearchParams().get("q") ?? "";
  const views = useViewsStore((state) => state.views);
  const loadViews = useViewsStore((state) => state.load);
  const addView = useViewsStore((state) => state.addView);
  const removeView = useViewsStore((state) => state.removeView);
  const [filters, setFilters] = useState<CatalogFilters>(() => ({
    ...EMPTY_FILTERS,
    query: requested,
    ...(focusListId ? { priceListId: focusListId } : {}),
  }));
  const [sort, setSort] = useState<CatalogSort>("name");
  const [activeViewId, setActiveViewId] = useState<string | null>(null);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);

  useEffect(() => {
    void loadViews().catch(() => undefined);
  }, [loadViews]);

  const filtered = useMemo(() => sortRows(filterRows(rows, filters), sort, filters.query), [rows, filters, sort]);
  const visible = filtered.slice(0, visibleCount);

  const changeFilters = (next: CatalogFilters) => {
    setFilters(next);
    setActiveViewId(null);
    setVisibleCount(PAGE_SIZE);
  };
  const changeSort = (next: CatalogSort) => {
    setSort(next);
    setActiveViewId(null);
    setVisibleCount(PAGE_SIZE);
  };
  const resetFilters = () => {
    setFilters(EMPTY_FILTERS);
    setActiveViewId(null);
    setVisibleCount(PAGE_SIZE);
  };
  const clearView = () => setActiveViewId(null);
  const applyView = (id: string) => {
    const view = views.find((item) => item.id === id);
    if (!view) return;
    setFilters(structuredClone(view.filters));
    setSort(view.sort);
    setActiveViewId(id);
    setVisibleCount(PAGE_SIZE);
  };
  const saveView = async (name: string) => {
    const view = await addView(name, filters, sort);
    setActiveViewId(view.id);
    return view;
  };
  const deleteView = async (id: string) => {
    await removeView(id);
    if (activeViewId === id) setActiveViewId(null);
  };

  return {
    filters,
    sort,
    views,
    activeViewId,
    filtered,
    visible,
    changeFilters,
    changeSort,
    resetFilters,
    applyView,
    clearView,
    saveView,
    deleteView,
    showMore: () => setVisibleCount((count) => count + PAGE_SIZE),
    hasMore: filtered.length > visibleCount,
  };
}
