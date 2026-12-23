export type StoreStatus = "active" | "pending" | "paused";
export const STORE_STATUSES: { key: StoreStatus; label: string }[] = [
  { key: "active", label: "Активные" },
  { key: "pending", label: "На модерации" },
  { key: "paused", label: "Приостановлены" },
];

export const STORE_STATUS_LABELS: Record<StoreStatus, string> = {
  active: "Активен",
  pending: "На модерации",
  paused: "Приостановлен",
};

export const STORE_STATUS_DOT: Record<StoreStatus, string> = {
  active: "bg-emerald-500",
  pending: "bg-amber-500",
  paused: "bg-muted-foreground/50",
};

export const STORE_STATUS_STYLE: Record<StoreStatus, string> = {
  active:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  pending: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
  paused: "border-border bg-muted/50 text-muted-foreground",
};
