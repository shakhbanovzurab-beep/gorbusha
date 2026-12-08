import { createManualSale, listSales } from "../api/sales-api";
import type { SalePeriod, SaleTotals, StoreSale } from "../domain/sale";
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

export async function recordManualSale(input: {
  customer: string;
  occurredAt: string | null;
  items: { sku: string; name: string; quantity: number; price: number; cost: number }[];
}): Promise<void> {
  await createManualSale(input);
}
