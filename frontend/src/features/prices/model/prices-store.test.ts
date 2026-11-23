import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

import { createVendor, listVendors } from "../api/prices-api";
import { usePricesStore } from "./prices-store";

vi.mock("../api/prices-api", () => ({
  createVendor: vi.fn(),
  listVendors: vi.fn(),
  listPriceLists: vi.fn(async () => []),
  createPriceList: vi.fn(),
  deletePriceList: vi.fn(),
  readPriceList: vi.fn(),
  replacePriceList: vi.fn(),
  uploadPriceList: vi.fn(),
}));

const supplier = { id: "vendor-1", name: "ТехноЛайн" };

describe("prices store", () => {
  beforeEach(() => {
    usePricesStore.setState({ suppliers: [], priceLists: [], products: {} });
    vi.mocked(createVendor).mockReset();
    vi.mocked(listVendors).mockReset();
  });

  it("returns an existing supplier without a request", async () => {
    usePricesStore.setState({ suppliers: [supplier] });

    await expect(usePricesStore.getState().addSupplier(" технолайн ")).resolves.toEqual({
      id: "vendor-1",
      name: "ТехноЛайн",
    });
    expect(createVendor).not.toHaveBeenCalled();
  });

  it("adds a new supplier and keeps it in the list", async () => {
    vi.mocked(createVendor).mockResolvedValue(supplier);

    await expect(usePricesStore.getState().addSupplier("  ТехноЛайн  ")).resolves.toEqual(supplier);
    expect(createVendor).toHaveBeenCalledWith("ТехноЛайн");
    expect(usePricesStore.getState().suppliers).toEqual([supplier]);
  });

  it("reloads and returns the supplier when the name already exists on the server", async () => {
    vi.mocked(createVendor).mockRejectedValue(new ApiError("vendor_exists", 409, "vendor_exists"));
    vi.mocked(listVendors).mockResolvedValue([supplier]);

    await expect(usePricesStore.getState().addSupplier("ТехноЛайн")).resolves.toEqual(supplier);
    expect(listVendors).toHaveBeenCalledOnce();
    expect(usePricesStore.getState().suppliers).toEqual([supplier]);
  });
});
