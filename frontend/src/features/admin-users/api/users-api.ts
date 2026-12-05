import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { AccountAction, AdminUserCard, UsersPage } from "../domain/contract";
import type { UserSearch } from "../domain/search";

const PAGE_SIZE = 25;

/** Search by exact email or a part of the name/company; the demo backend returns the whole directory without a query. */
export async function searchUsers(search: UserSearch, cursor: string | null): Promise<UsersPage> {
  const page = await dataOf(
    apiClient.GET("/v1/admin/users", { params: { query: { ...search, cursor, limit: PAGE_SIZE } } }),
  );
  return page as UsersPage;
}

/** The directory of accounts, newest first; the kind filter stays in the admin panel. */
export async function listUsers(cursor: string | null): Promise<UsersPage> {
  const page = await dataOf(apiClient.GET("/v1/admin/users", { params: { query: { cursor, limit: PAGE_SIZE } } }));
  return page as UsersPage;
}

/** The card: profile, state, sessions, sign-ins and AI spend. */
export async function readUser(id: string): Promise<AdminUserCard> {
  const card = await dataOf(apiClient.GET("/v1/admin/users/{user_id}", { params: { path: { user_id: id } } }));
  return card as AdminUserCard;
}

export interface SupplierDraft {
  email: string;
  password: string;
  full_name: string;
  company_name: string;
  home: "ru" | "eu";
}

/** The operator opens a supplier login and its account; no email code is involved. */
export async function createSupplier(draft: SupplierDraft): Promise<{ account_id: string; slug: string }> {
  const answer = await dataOf(apiClient.POST("/v1/admin/suppliers", { body: draft }));
  return answer as { account_id: string; slug: string };
}

/** Block or unblock the person's account; the answer is 204 and one audit record. */
export async function actOnAccount(
  accountId: string,
  action: AccountAction,
  reasonCode: string,
): Promise<void> {
  const params = { path: { account_id: accountId } };
  const body = { reason_code: reasonCode };
  await dataOf(
    action === "block"
      ? apiClient.POST("/v1/admin/accounts/{account_id}/block", { params, body })
      : apiClient.POST("/v1/admin/accounts/{account_id}/unblock", { params, body }),
  );
}

