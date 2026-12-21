import { beforeEach, describe, expect, it, vi } from "vitest";

import { uploadPriceList } from "@/features/prices/api/prices-api";

import { importProducts, importStatus, type StoreImportOut } from "../api/products-api";
import { importPriceList } from "./price-import";

vi.mock("@/features/prices/api/prices-api", () => ({
  uploadPriceList: vi.fn(),
}));

vi.mock("../api/products-api", () => ({
  importProducts: vi.fn(),
  importStatus: vi.fn(),
}));

const done = (overrides: Partial<StoreImportOut> = {}): StoreImportOut => ({
  id: "job-1",
  status: "done",
  created: 1,
  updated: 2,
  removed: 3,
  skipped: 4,
  problems: [],
  error: null,
  ...overrides,
});

describe("store price import", () => {
  beforeEach(() => {
    vi.mocked(uploadPriceList).mockReset();
    vi.mocked(importProducts).mockReset();
    vi.mocked(importStatus).mockReset();
  });

  it("sends replace mode and returns the removed count", async () => {
    const file = new File(["name,sku\nPhone,B-2\n"], "price.csv", { type: "text/csv" });
    vi.mocked(uploadPriceList).mockResolvedValue("upload-1");
    vi.mocked(importProducts).mockResolvedValue(done());

    const summary = await importPriceList(file, "replace");

    expect(uploadPriceList).toHaveBeenCalledWith(file);
    expect(importProducts).toHaveBeenCalledWith("upload-1", true);
    expect(summary).toEqual({
      created: 1,
      updated: 2,
      removed: 3,
      skipped: 4,
      problems: [],
    });
  });

  it("updates existing goods by default", async () => {
    vi.mocked(uploadPriceList).mockResolvedValue("upload-2");
    vi.mocked(importProducts).mockResolvedValue(done({ created: 0, updated: 1, removed: 0 }));

    await importPriceList(new File(["x"], "price.csv"));

    expect(importProducts).toHaveBeenCalledWith("upload-2", false);
  });
});
