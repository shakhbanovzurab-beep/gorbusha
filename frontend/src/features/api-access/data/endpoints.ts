import type { ApiAccount } from "../domain/contract";
import { CATALOG_ENDPOINTS } from "./catalog-endpoints";
import { COMMERCE_ENDPOINTS } from "./commerce-endpoints";
import type { ApiEndpointDoc } from "./endpoint-types";
import { PARTNER_ENDPOINTS } from "./partner-endpoints";

/** Описание открытого API: одни и те же маршруты, но набор виден по правам роли. */
export const API_ENDPOINTS: ApiEndpointDoc[] = [
  ...CATALOG_ENDPOINTS,
  ...COMMERCE_ENDPOINTS,
  ...PARTNER_ENDPOINTS,
];

export const endpointsFor = (account: ApiAccount) => API_ENDPOINTS.filter((item) => item.accounts.includes(account));
