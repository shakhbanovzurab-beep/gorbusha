import type { OrderOut } from "../api/orders-api";
import type { Order, OrderSource, OrderStatus } from "../domain/orders";

export function orderOf(row: OrderOut): Order {
  return {
    id: row.id,
    number: row.number,
    storeName: row.store_name,
    storeAvatarUrl: row.store_avatar_url ?? null,
    city: row.store_city,
    contact: row.store_contact || row.store_name,
    phone: row.store_phone,
    profile: row.store_profile,
    address: row.store_address,
    telegram: row.store_telegram,
    createdAt: Date.parse(row.created_at),
    status: row.status as OrderStatus,
    source: row.source as OrderSource,
    payment: row.payment as Order["payment"],
    delivery: row.delivery as Order["delivery"],
    items: row.items.map((item) => ({
      id: item.id,
      name: item.name,
      sku: item.sku ?? "",
      country: item.country ?? "",
      quantity: item.quantity,
      price: Number(item.price),
    })),
    comment: row.comment,
  };
}
