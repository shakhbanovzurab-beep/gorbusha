import { create } from "zustand";

import type { MarkupRule } from "@/features/prices/domain/markup";

import {
  clearAllOverrides,
  createMarkupRule,
  deleteMarkupRule,
  listMarkupRules,
  toggleMarkupRule,
  updateMarkupRule,
} from "./markup-api";

interface MarkupState {
  rules: MarkupRule[];
  loaded: boolean;
  load: () => Promise<void>;
  addRule: (rule: Omit<MarkupRule, "id">) => Promise<MarkupRule>;
  updateRule: (id: string, rule: Omit<MarkupRule, "id">) => Promise<MarkupRule>;
  removeRule: (id: string) => Promise<void>;
  toggleRule: (id: string) => Promise<MarkupRule>;
  clearAll: () => Promise<void>;
}

export const useMarkupStore = create<MarkupState>((set) => ({
  rules: [],
  loaded: false,
  load: async () => {
    const rules = await listMarkupRules();
    set({ rules, loaded: true });
  },
  addRule: async (rule) => {
    const created = await createMarkupRule(rule);
    set((state) => ({ rules: [...state.rules, created] }));
    return created;
  },
  updateRule: async (id, rule) => {
    const updated = await updateMarkupRule(id, rule);
    set((state) => ({
      rules: state.rules.map((item) => (item.id === id ? updated : item)),
    }));
    return updated;
  },
  removeRule: async (id) => {
    await deleteMarkupRule(id);
    set((state) => ({ rules: state.rules.filter((item) => item.id !== id) }));
  },
  toggleRule: async (id) => {
    const updated = await toggleMarkupRule(id);
    set((state) => ({
      rules: state.rules.map((item) => (item.id === id ? updated : item)),
    }));
    return updated;
  },
  clearAll: async () => {
    await clearAllOverrides();
  },
}));
