import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type {
  CheckoutRequest,
  CheckoutResponse,
  PlansResponse,
  SalesInquiryRequest,
  SalesInquiryResponse,
} from "../domain/contract";

export const upgradeApi = {
  /** The plans in the account's currency, the person's own and effective plan, and the month's minutes. */
  plans: (): Promise<PlansResponse> => dataOf(apiClient.GET("/v1/billing/plans")),
  /** The acquirer's page; until one is configured the server answers `payments_unavailable`. */
  checkout: (body: CheckoutRequest): Promise<CheckoutResponse> =>
    dataOf(apiClient.POST("/v1/billing/checkout", { body })),
  salesInquiry: (body: SalesInquiryRequest): Promise<SalesInquiryResponse> =>
    dataOf(apiClient.POST("/v1/billing/sales-inquiry", { body })),
};
