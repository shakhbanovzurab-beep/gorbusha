import type { components } from "@/lib/api/generated/schema";

/** Что сервер отдаёт администратору об аккаунтах (`/v1/admin/users*`). */
export type AdminUserBase = components["schemas"]["AdminUser"];
export type AccountState = components["schemas"]["AccountState"];
export type AccountAction = "block" | "unblock";

/** Which side of the platform an account belongs to. */
export type AccountKind = "supplier" | "store";

/**
 * The identity contract has no account kind yet; the admin panel needs one to account for suppliers and shops
 * separately. The fields stay optional so a backend that has not shipped them still renders as one list.
 */
export interface AccountIdentity {
  account_kind?: AccountKind;
  account_status?: "pending" | "active" | "paused" | "frozen";
  company?: string;
  company_id?: string;
  city?: string;
  account_detail?: string;
}

export type AdminUser = AdminUserBase & AccountIdentity;

export type AdminUserCard = Omit<components["schemas"]["AdminUserCard"], "user"> & {
  user: AdminUser;
};

export type UsersPage = Omit<components["schemas"]["Page_AdminUser_"], "items"> & {
  items: AdminUser[];
};

/** The admin's form of a new account: a supplier or a store and its email login (ADR 0095). */
export interface AccountDraft {
  kind: "supplier" | "store";
  email: string;
  password: string;
  full_name: string;
  company_name: string;
  // Только магазин: регистрационный взнос он оплачивает в кабинете.
  awaiting_payment: boolean;
}
