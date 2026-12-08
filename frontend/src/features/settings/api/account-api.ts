import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type AccountView = components["schemas"]["AccountView"];
export type PortalScope = "supplier" | "store";

export interface SupplierProfileInput {
  contactName: string;
  phone: string;
  telegramUsername: string;
}

export interface StoreProfileInput {
  profile: string;
  address: string;
  contactName: string;
  phone: string;
  telegramUsername: string;
}

/** The panel's account is chosen by the header; without it the backend picks the primary account. */
function headed(role: PortalScope | null): { headers?: { "X-Portal-Role": PortalScope } } {
  return role === null ? {} : { headers: { "X-Portal-Role": role } };
}

export async function readAccount(role: PortalScope | null): Promise<AccountView> {
  return dataOf(apiClient.GET("/v1/account", headed(role)));
}

export function changeAccountName(role: PortalScope, name: string): Promise<AccountView> {
  return dataOf(apiClient.PATCH("/v1/account", { ...headed(role), body: { name } }));
}

export function changeSupplierProfile(role: PortalScope, body: SupplierProfileInput): Promise<AccountView> {
  return dataOf(
    apiClient.PATCH("/v1/account/supplier", {
      ...headed(role),
      body: {
        contact_name: body.contactName,
        phone: body.phone,
        telegram_username: body.telegramUsername,
      },
    }),
  );
}

export function changeStoreProfile(role: PortalScope, body: StoreProfileInput): Promise<AccountView> {
  return dataOf(
    apiClient.PATCH("/v1/account/store", {
      ...headed(role),
      body: {
        profile: body.profile,
        address: body.address,
        contact_name: body.contactName,
        phone: body.phone,
        telegram_username: body.telegramUsername,
      },
    }),
  );
}

export function putAccountAvatar(role: PortalScope, image: Blob): Promise<AccountView> {
  return dataOf(
    apiClient.PUT("/v1/account/avatar", {
      ...headed(role),
      body: image as never,
      bodySerializer: (body: unknown) => body as Blob,
      headers: { "content-type": image.type },
    }),
  );
}

export function deleteAccountAvatar(role: PortalScope): Promise<AccountView> {
  return dataOf(apiClient.DELETE("/v1/account/avatar", headed(role)));
}

export function changeMinOrder(role: PortalScope | null, minOrder: number): Promise<AccountView> {
  return dataOf(
    apiClient.PATCH("/v1/account/min-order", {
      ...headed(role),
      body: { min_order: minOrder },
    }),
  );
}
