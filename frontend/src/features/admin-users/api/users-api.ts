import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { AccountDraft, AdminUserCard, BlockAction, OpenedAccount, UsersPage } from "../domain/contract";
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

/** The admin opens a supplier or a store login and its account; nobody registers on their own (ADR 0095). */
export function openAccount(draft: AccountDraft): Promise<OpenedAccount> {
  return dataOf(apiClient.POST("/v1/admin/accounts", { body: draft }));
}

/** The admin hands the person a new password; every session of theirs ends. */
export async function assignPassword(userId: string, password: string): Promise<void> {
  const params = { path: { user_id: userId } };
  await dataOf(apiClient.POST("/v1/admin/users/{user_id}/password", { params, body: { password } }));
}

/** Delete the person's account at once: sessions end now, the data is erased in the background. */
export async function deleteUser(userId: string): Promise<void> {
  await dataOf(apiClient.DELETE("/v1/admin/users/{user_id}", { params: { path: { user_id: userId } } }));
}

/** Block or unblock the person's account; the answer is 204 and one audit record. */
export async function actOnAccount(accountId: string, action: BlockAction, reasonCode: string): Promise<void> {
  const params = { path: { account_id: accountId } };
  const body = { reason_code: reasonCode };
  await dataOf(
    action === "block"
      ? apiClient.POST("/v1/admin/accounts/{account_id}/block", { params, body })
      : apiClient.POST("/v1/admin/accounts/{account_id}/unblock", { params, body }),
  );
}

/** The owner took the store's payment in cash: the waiting account opens. Repeating it changes nothing. */
export async function confirmPayment(accountId: string): Promise<void> {
  const params = { path: { account_id: accountId } };
  await dataOf(apiClient.POST("/v1/admin/accounts/{account_id}/payment-received", { params }));
}
