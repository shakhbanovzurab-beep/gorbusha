import { create } from "zustand";

import type { CatalogFilters, CatalogSort } from "@/features/prices/domain/catalog-view";

import { createSavedView, deleteSavedView, listSavedViews, type SavedView } from "./views-api";

interface ViewsState {
  views: SavedView[];
  loaded: boolean;
  load: () => Promise<void>;
  addView: (name: string, filters: CatalogFilters, sort: CatalogSort) => Promise<SavedView>;
  removeView: (id: string) => Promise<void>;
}

export type { SavedView };

export const useViewsStore = create<ViewsState>((set) => ({
  views: [],
  loaded: false,
  load: async () => {
    const views = await listSavedViews();
    set({ views, loaded: true });
  },
  addView: async (name, filters, sort) => {
    const view = await createSavedView(name, filters, sort);
    set((state) => ({ views: [...state.views, view] }));
    return view;
  },
  removeView: async (id) => {
    await deleteSavedView(id);
    set((state) => ({ views: state.views.filter((view) => view.id !== id) }));
  },
}));
