import type { AccountKind } from "./contract";

export type AccountKindFilter = "all" | AccountKind;

export const ACCOUNT_KIND_LABELS: Record<AccountKind, string> = {
  supplier: "Поставщик",
  store: "Магазин",
};

export const ACCOUNT_KIND_FILTERS: { key: AccountKindFilter; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "supplier", label: "Поставщики" },
  { key: "store", label: "Магазины" },
];

/** `?kind=store` from the address, or all accounts when the value is absent or unknown. */
export function parseAccountKind(value: string | null | undefined): AccountKindFilter {
  return value === "supplier" || value === "store" ? value : "all";
}

export const kindLabel = (kind: AccountKind | undefined) => (kind ? ACCOUNT_KIND_LABELS[kind] : "Аккаунт");
