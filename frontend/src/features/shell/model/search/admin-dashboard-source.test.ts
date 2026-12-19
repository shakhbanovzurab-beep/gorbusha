import { describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ get: vi.fn() }));
const ecosystem = vi.hoisted(() => ({ reportOf: vi.fn() }));

vi.mock("@/lib/api/app-client", () => ({ apiClient: { GET: api.get } }));
vi.mock("@/lib/api/client", () => ({ dataOf: vi.fn(async (call: unknown) => call) }));
vi.mock("@/features/admin-dashboard/model/ecosystem", () => ecosystem);

import { adminDashboardSource } from "./admin-dashboard-source";

describe("admin dashboard search source", () => {
  it("finds stores, suppliers and recent orders", async () => {
    const raw = { ok: true };
    api.get.mockResolvedValue(raw);
    ecosystem.reportOf.mockReturnValue({
      storeRows: [{ id: "s-1", name: "ТехноМир", city: "Москва", status: "active", lastOrder: null, lastSale: null }],
      supplierRows: [
        { id: "p-1", name: "ТехноМир Опт", city: "Казань", status: "verified", lastOrder: null, lastImport: null },
      ],
      recent: [
        {
          id: "o-1",
          number: "ЗК-42",
          store: "ТехноМир",
          supplier: "ТехноМир Опт",
          amount: 100,
          status: "sent",
          createdAt: Date.parse("2026-12-19T10:00:00Z"),
        },
      ],
    });

    const source = adminDashboardSource();
    const hits = await source.search("техномир");

    expect(api.get).toHaveBeenCalledWith("/v1/admin/analytics/ecosystem", {
      params: { query: { period: "all" } },
    });
    expect(hits.map((hit) => hit.id)).toEqual(expect.arrayContaining(["store:s-1", "supplier:p-1", "order:o-1"]));
    expect(hits.every((hit) => hit.source === "dashboard" && hit.href === "/admin/dashboard")).toBe(true);
  });
});
