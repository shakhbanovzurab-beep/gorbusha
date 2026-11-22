export type SupplierStatus = "verified" | "new";

/** A supplier as the shop sees it in the directory: who they are, how they deliver and how they are rated. */
export interface SupplierProfile {
  id: string;
  name: string;
  legalName: string;
  city: string;
  address: string;
  contact: string;
  phone: string;
  email: string;
  specialization: string;
  description: string;
  since: string;
  rating: number;
  deliveryDays: number;
  /** Minimum order in rubles; 0 means no minimum. */
  minOrder: number;
  status: SupplierStatus;
  tags: string[];
}

export const SUPPLIER_STATUS_LABELS: Record<SupplierStatus, string> = {
  verified: "Проверенный",
  new: "Новый партнёр",
};

export const SUPPLIER_STATUS_STYLE: Record<SupplierStatus, string> = {
  verified:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-400",
  new: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-400",
};
