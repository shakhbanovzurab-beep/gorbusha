import { beforeEach, describe, expect, it, vi } from "vitest";

const client = vi.hoisted(() => ({ GET: vi.fn() }));
vi.mock("@/lib/api/app-client", () => ({ apiClient: client }));

const { listStores } = await import("./stores-api");

const ok = (data: unknown) => Promise.resolve({ data, response: new Response(null, { status: 200 }) });

beforeEach(() => vi.clearAllMocks());

describe("the store directory API", () => {
  it("passes the cursor, the trimmed search and the status facet", async () => {
    client.GET.mockReturnValueOnce(ok({ items: [], next_cursor: "next" }));

    const page = await listStores("cursor", "  Shop  ", "paused");

    expect(client.GET).toHaveBeenCalledWith("/v1/stores", {
      headers: { "X-Portal-Role": "supplier" },
      params: {
        query: { cursor: "cursor", limit: 50, query: "Shop", status: "paused" },
      },
    });
    expect(page.next_cursor).toBe("next");
  });

  it("omits an empty search and the all-status facet", async () => {
    client.GET.mockReturnValueOnce(ok({ items: [], next_cursor: null }));

    await listStores(null, "   ", null);

    expect(client.GET).toHaveBeenCalledWith("/v1/stores", {
      headers: { "X-Portal-Role": "supplier" },
      params: { query: { cursor: null, limit: 50, query: undefined, status: undefined } },
    });
  });
});
