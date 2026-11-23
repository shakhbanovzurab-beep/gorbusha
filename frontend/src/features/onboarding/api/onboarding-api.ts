import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { AccountCreated, AccountKind } from "../domain/contract";

/** Creates the supplier or store account; its mailbox is provisioned by the server. */
export function createAccount(body: { kind: AccountKind; name: string; seats: number }): Promise<AccountCreated> {
  return dataOf(apiClient.POST("/v1/accounts", { body }));
}
