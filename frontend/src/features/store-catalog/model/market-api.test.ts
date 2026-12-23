import { HttpResponse, http } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, expect, it, vi } from "vitest";

import { cachedMarket, listMarket, marketChanged } from "./market-api";

const BULK = "*/api/v2/catalog/market/bulk";
const PAGE = "*/v1/catalog/market";
const server = setupServer();

// Клиент запоминает fetch при создании, поэтому создаётся при обращении — уже после подмены сети.
vi.mock("@/lib/api/app-client", async () => {
  const { createApiClient } = await import("@/lib/api/client");
  return {
    get apiClient() {
      return createApiClient("http://api.test");
    },
  };
});

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const refusal = (status: number, code: string) =>
  http.get(BULK, () => HttpResponse.json({ error: { code, request_id: "0199a3c2" }, detail: code }, { status }));

it("does not turn one refused request into a walk over every page", async () => {
  let pages = 0;
  const walked = http.get(PAGE, () => {
    pages += 1;
    return HttpResponse.json({ items: [], next_cursor: null });
  });
  server.use(refusal(503, "service_unavailable"), walked);
  await expect(listMarket()).rejects.toMatchObject({ status: 503 });
  expect(pages).toBe(0);
});

it("walks the pages of a backend that has no snapshot", async () => {
  server.use(
    refusal(404, "not_found"),
    http.get(PAGE, () => HttpResponse.json({ items: [], next_cursor: null })),
  );
  await expect(listMarket()).resolves.toEqual([]);
});

const row = (name: string) => ({
  catalog_product_id: name,
  listing_id: name,
  key: name,
  name,
  brand: "Apple",
  storage: null,
  color: null,
  sameness: name,
  category: "phones",
  price: "100.00",
  stock: 1,
  supplier: { id: "s1", name: "Поставщик" },
  supplier_count: 1,
  offers: [],
  updated_at: "2026-12-22T00:00:00Z",
});

it("reads again after a change instead of joining the request that left before it", async () => {
  const answers: ((name: string) => void)[] = [];
  server.use(
    http.get(BULK, async () => {
      const name = await new Promise<string>((resolve) => answers.push(resolve));
      return HttpResponse.json({ items: [row(name)] });
    }),
  );
  const before = listMarket();
  await vi.waitFor(() => expect(answers).toHaveLength(1));
  expect(listMarket()).toBe(before);
  marketChanged();
  const after = listMarket();
  await vi.waitFor(() => expect(answers).toHaveLength(2));
  answers[1]?.("new");
  await after;
  answers[0]?.("old");
  await before;
  expect(cachedMarket()?.map((item) => item.product.name)).toEqual(["new"]);
});
