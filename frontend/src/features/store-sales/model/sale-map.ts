import type { SaleOut } from "../api/sales-api";
import type { StoreSale } from "../domain/sale";

export function saleOf(row: SaleOut): StoreSale {
  return {
    id: row.id,
    number: row.number,
    at: Date.parse(row.occurred_at),
    channel: row.channel as StoreSale["channel"],
    customer: row.customer || "Без покупателя",
    status: row.status as StoreSale["status"],
    statusReason: row.status_reason ?? undefined,
    items: row.items.map((item) => ({
      id: item.id,
      sku: item.sku,
      name: item.name,
      quantity: item.quantity,
      price: Number(item.price),
      cost: Number(item.cost),
    })),
    botUsername: row.bot_username ?? undefined,
    manager: row.manager ?? undefined,
    customerPhone: row.customer_phone ?? undefined,
    customerUsername: row.customer_username ?? undefined,
    customerAddress: row.customer_address ?? undefined,
  };
}
