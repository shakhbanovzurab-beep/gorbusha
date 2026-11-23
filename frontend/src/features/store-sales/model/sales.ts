import { listSales } from "../api/sales-api";
import type { StoreSale } from "../domain/sale";
import { saleOf } from "./sale-map";

export async function loadSales(): Promise<StoreSale[]> {
  const page = await listSales({ period: 0, limit: 200 });
  return page.items.map(saleOf);
}
