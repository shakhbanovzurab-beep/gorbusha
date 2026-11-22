import { create } from "zustand";

import type { MarkupKind, MarkupOverride, MarkupOverrides, MarkupRule } from "@/features/prices/domain/markup";

const SEED_RULES: MarkupRule[] = [
  { id: "rule-all", scope: "all", target: "all", kind: "percent", value: 15, active: true, priority: 0 },
  { id: "rule-phones", scope: "category", target: "phones", kind: "percent", value: 10, active: true, priority: 20 },
  {
    id: "rule-accessories",
    scope: "category",
    target: "accessories",
    kind: "fixed",
    value: 1000,
    active: true,
    priority: 20,
  },
  { id: "rule-global", scope: "supplier", target: "sup-global", kind: "percent", value: 5, active: true, priority: 10 },
];

interface MarkupState {
  rules: MarkupRule[];
  overrides: MarkupOverrides;
  addRule: (rule: Omit<MarkupRule, "id">) => void;
  updateRule: (id: string, patch: Partial<Omit<MarkupRule, "id">>) => void;
  removeRule: (id: string) => void;
  toggleRule: (id: string) => void;
  setOverride: (key: string, override: MarkupOverride) => void;
  setOverrides: (keys: string[], override: MarkupOverride) => void;
  clearOverride: (key: string) => void;
  clearOverrides: () => void;
}

export const useMarkupStore = create<MarkupState>((set) => ({
  rules: SEED_RULES,
  overrides: {},
  addRule: (rule) => set((state) => ({ rules: [...state.rules, { ...rule, id: crypto.randomUUID() }] })),
  updateRule: (id, patch) =>
    set((state) => ({ rules: state.rules.map((rule) => (rule.id === id ? { ...rule, ...patch } : rule)) })),
  removeRule: (id) => set((state) => ({ rules: state.rules.filter((rule) => rule.id !== id) })),
  toggleRule: (id) =>
    set((state) => ({
      rules: state.rules.map((rule) => (rule.id === id ? { ...rule, active: !rule.active } : rule)),
    })),
  setOverride: (key, override) => set((state) => ({ overrides: { ...state.overrides, [key]: override } })),
  setOverrides: (keys, override) =>
    set((state) => {
      const overrides = { ...state.overrides };
      for (const key of keys) overrides[key] = override;
      return { overrides };
    }),
  clearOverride: (key) =>
    set((state) => {
      const overrides = { ...state.overrides };
      delete overrides[key];
      return { overrides };
    }),
  clearOverrides: () => set({ overrides: {} }),
}));

export type { MarkupKind };
