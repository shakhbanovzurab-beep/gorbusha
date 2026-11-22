import type { ApiAccount, ApiScope } from "../domain/contract";
import { authorize, errorResponse, recordRequest } from "./access";
import { CATALOG, ORDERS, ordersFor, STORES, SUPPLIERS } from "./fixtures";
import { MockApiError } from "./registry";
import type { StoredKey } from "./seed-keys";
import { emitEvent } from "./webhooks";

interface OrderBody {
  supplier_id?: string;
  items?: { sku?: string; quantity?: number }[];
  comment?: string;
}

const created: typeof ORDERS = [];

/** Маршрут → право, которое проверяется до чтения данных. */
export function scopeFor(method: string, path: string): ApiScope | null {
  if (path === "/v1/open/catalog/products") return "catalog:read";
  if (path === "/v1/open/catalog/stock") return "stock:read";
  if (path === "/v1/open/prices") return "prices:read";
  if (path.startsWith("/v1/open/prices/")) return "prices:write";
  if (path.startsWith("/v1/open/stock/")) return "stock:write";
  if (path === "/v1/open/orders") return method === "POST" ? "orders:write" : "orders:read";
  if (path.startsWith("/v1/open/orders/")) return "orders:write";
  if (path === "/v1/open/suppliers") return "suppliers:read";
  if (path === "/v1/open/stores") return "stores:read";
  return null;
}

const skuOf = (path: string) => decodeURIComponent(path.split("/").at(-1) ?? "");

/** Ответ открытого API по пути; используется и внешним вызовом, и пробным запросом из документации. */
export function readOpen(account: ApiAccount, path: string, body?: unknown, url?: URL): unknown {
  if (path === "/v1/open/catalog/products") {
    const limit = Number(url?.searchParams.get("limit") ?? 20);
    return { items: CATALOG.slice(0, Number.isFinite(limit) ? limit : 20), next_cursor: null };
  }
  if (path === "/v1/open/catalog/stock") {
    return {
      items: CATALOG.map((item) => ({ sku: item.sku, stock: item.stock, updated_at: item.updated_at })),
    };
  }
  if (path === "/v1/open/prices") {
    return {
      items: CATALOG.map((item) => ({
        sku: item.sku,
        price: item.price,
        supplier_id: item.supplier.id,
        price_list_id: `price-${item.supplier.id}`,
        updated_at: item.updated_at,
      })),
    };
  }
  if (path === "/v1/open/orders") return { items: [...created, ...ordersFor(account)] };
  if (path === "/v1/open/suppliers") return { items: SUPPLIERS };
  if (path === "/v1/open/stores") return { items: STORES };

  if (path.startsWith("/v1/open/prices/")) {
    const sku = skuOf(path);
    const item = CATALOG.find((product) => product.sku === sku);
    if (!item) throw new MockApiError(404, "product_not_found");
    const price = Number((body as { price?: number } | undefined)?.price);
    if (!Number.isFinite(price) || price <= 0) throw new MockApiError(422, "price_invalid");
    item.price = price;
    emitEvent(account, "catalog.price_changed");
    return { sku, price, updated_at: new Date().toISOString() };
  }

  if (path.startsWith("/v1/open/stock/")) {
    const sku = skuOf(path);
    const item = CATALOG.find((product) => product.sku === sku);
    if (!item) throw new MockApiError(404, "product_not_found");
    const stock = Number((body as { stock?: number } | undefined)?.stock);
    if (!Number.isInteger(stock) || stock < 0) throw new MockApiError(422, "stock_invalid");
    item.stock = stock;
    emitEvent(account, "catalog.stock_changed");
    return { sku, stock, updated_at: new Date().toISOString() };
  }

  if (path.startsWith("/v1/open/orders/")) {
    const id = skuOf(path);
    const order = [...created, ...ORDERS].find((item) => item.id === id || item.number === id);
    if (!order) throw new MockApiError(404, "order_not_found");
    const status = (body as { status?: string } | undefined)?.status;
    if (!status) throw new MockApiError(422, "status_required");
    order.status = status as typeof order.status;
    emitEvent("supplier", "order.status_changed");
    emitEvent("store", "order.status_changed");
    return { id: order.id, status: order.status, updated_at: new Date().toISOString() };
  }

  throw new MockApiError(404, "not_found");
}

function createOrder(account: ApiAccount, body: OrderBody) {
  if (account !== "store") throw new MockApiError(403, "scope_denied");
  if (!body.items?.length) throw new MockApiError(422, "items_required");
  const items = body.items.map((line) => {
    const product = CATALOG.find((item) => item.sku === line.sku);
    if (!product) throw new MockApiError(404, "product_not_found");
    const quantity = Number(line.quantity);
    if (!Number.isInteger(quantity) || quantity < 1) throw new MockApiError(422, "quantity_invalid");
    return { sku: product.sku, name: product.name, quantity, price: product.price };
  });
  const total = items.reduce((sum, item) => sum + item.price * item.quantity, 0);
  const number = `ЗК-${2051 + created.length}`;
  const order = {
    id: number,
    number,
    supplier: { id: body.supplier_id ?? "sup-techno", name: "ТехноЛайн" },
    status: "sent" as const,
    total,
    currency: "RUB",
    items,
    created_at: new Date().toISOString(),
  };
  created.unshift(order);
  emitEvent("supplier", "order.created");
  return { ...order, comment: body.comment };
}

/** Полный обработчик внешнего вызова: право, данные, журнал и конверт ошибки. */
export async function handleOpen(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const path = url.pathname;
  const scope = scopeFor(request.method, path);
  const started = performance.now();
  let account: ApiAccount = "supplier";
  let usedKey: StoredKey | null = null;
  try {
    if (!scope) throw new MockApiError(404, "not_found");
    const authorized = authorize(request, scope);
    account = authorized.account;
    usedKey = authorized.key;
    const body = ["POST", "PUT", "PATCH"].includes(request.method) ? await request.json().catch(() => null) : undefined;
    const result =
      request.method === "POST" && path === "/v1/open/orders"
        ? createOrder(account, (body as OrderBody | null) ?? {})
        : readOpen(account, path, body, url);
    const status = request.method === "POST" ? 201 : 200;
    recordRequest(account, usedKey, request, status, Math.round(performance.now() - started), null);
    return Response.json(result, { status });
  } catch (error) {
    const failure = error instanceof MockApiError ? error : new MockApiError(500, "internal_error");
    // Запрос без известного ключа не принадлежит ни одному аккаунту, поэтому в журнал не попадает.
    if (usedKey)
      recordRequest(account, usedKey, request, failure.status, Math.round(performance.now() - started), failure.code);
    return errorResponse(failure);
  }
}
