export type SupplierStatus = "verified" | "new" | "active" | "paused" | "pending" | "frozen";

/** A real supplier of the platform as the shop's directory shows it: range and contacts. */
export interface SupplierProfile {
  id: string;
  name: string;
  city: string;
  status: SupplierStatus;
  rating: number | null;
  contactName: string;
  phone: string;
  telegramUsername: string;
  /** Minimum order in rubles; 0 means no minimum. */
  minOrder: number;
  products: number;
  offers: number;
  minPrice: number | null;
  maxPrice: number | null;
  categories: string[];
  updatedAt: string | null;
  avatarUrl: string | null;
}

export type SupplierOption = Pick<SupplierProfile, "id" | "name">;

export const SUPPLIER_STATUS_LABELS: Record<SupplierStatus, string> = {
  verified: "Проверенный",
  new: "Новый партнёр",
  active: "Активный",
  paused: "На паузе",
  pending: "На проверке",
  frozen: "Заморожен",
};

export const SUPPLIER_STATUS_STYLE: Record<SupplierStatus, string> = {
  verified:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  new: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-400",
  active:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  paused: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
  pending: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-400",
  frozen: "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-900 dark:bg-rose-950 dark:text-rose-400",
};
