import { HttpResponse, http } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, expect, it, vi } from "vitest";

import { listCatalog } from "./catalog-api";

const BULK = "*/api/v2/catalog/bulk";
const PAGE = "*/v1/catalog/products";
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
  await expect(listCatalog()).rejects.toMatchObject({ status: 503 });
  expect(pages).toBe(0);
});

it("walks the pages of a backend that has no snapshot", async () => {
  server.use(
    refusal(404, "not_found"),
    http.get(PAGE, () => HttpResponse.json({ items: [], next_cursor: null })),
  );
  await expect(listCatalog()).resolves.toEqual([]);
});
