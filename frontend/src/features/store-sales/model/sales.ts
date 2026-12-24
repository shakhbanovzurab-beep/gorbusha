import type { DocumentLinkRequest, SharedDocumentLink } from "@/lib/open-pdf";

import {
  bulkDeleteSales,
  bulkSetSaleStatus,
  createManualSale,
  deleteSale,
  listSales,
  putSaleItems,
  saleInvoiceLink,
  setSaleStatus,
} from "../api/sales-api";
import type { SalePeriod, SaleStatus, SaleTotals, StoreSale } from "../domain/sale";
import { linesBody, type SaleLineDraft } from "../domain/sale-lines";
import { saleOf } from "./sale-map";

export interface SalesPage {
  items: StoreSale[];
  nextCursor: string | null;
  totals: SaleTotals;
}

export async function loadSales(filters: { period: SalePeriod; query?: string; cursor?: string }): Promise<SalesPage> {
  const page = await listSales(filters);
  return {
    items: page.items.map(saleOf),
    nextCursor: page.next_cursor ?? null,
    totals: {
      paidCount: page.totals.paid_count,
      revenue: Number(page.totals.revenue),
      average: Number(page.totals.average),
      margin: Number(page.totals.margin),
      pendingCount: page.totals.pending_count,
      refundedCount: page.totals.refunded_count,
      telegramCount: page.totals.telegram_count,
      telegramRevenue: Number(page.totals.telegram_revenue),
      telegramShare: page.totals.telegram_share,
    },
  };
}

export async function changeSaleStatus(saleId: string, status: SaleStatus, reason: string): Promise<StoreSale> {
  return saleOf(await setSaleStatus(saleId, status, reason));
}

export async function changeSaleItems(saleId: string, lines: SaleLineDraft[]): Promise<StoreSale> {
  return saleOf(await putSaleItems(saleId, linesBody(lines)));
}

export async function removeSale(saleId: string): Promise<void> {
  await deleteSale(saleId);
}

export function loadSaleInvoice(saleId: string, request: DocumentLinkRequest): Promise<SharedDocumentLink> {
  return saleInvoiceLink(saleId, request);
}

export async function removeSales(ids: string[]): Promise<number> {
  return (await bulkDeleteSales(ids)).deleted;
}

export async function changeSalesStatus(ids: string[], status: SaleStatus, reason: string): Promise<number> {
  return (await bulkSetSaleStatus(ids, status, reason)).updated;
}

export async function recordManualSale(input: {
  customer: string;
  occurredAt: string | null;
  items: { sku: string; name: string; quantity: number; price: number; cost: number }[];
}): Promise<void> {
  await createManualSale(input);
}
