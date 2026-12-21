import { beforeEach, describe, expect, it, vi } from "vitest";

import { uploadPriceList } from "@/features/prices/api/prices-api";

import {
  createStorePriceList,
  deleteStorePriceList,
  listStorePriceLists,
  replaceStorePriceListFile,
  type StorePriceListOut,
} from "../api/price-lists-api";
import { createPriceListFile, loadPriceLists, removePriceList, replacePriceListFile } from "./price-import";

vi.mock("@/features/prices/api/prices-api", () => ({
  uploadPriceList: vi.fn(),
}));

vi.mock("../api/price-lists-api", () => ({
  createStorePriceList: vi.fn(),
  deleteStorePriceList: vi.fn(),
  listStorePriceLists: vi.fn(),
  readStorePriceList: vi.fn(),
  replaceStorePriceListFile: vi.fn(),
}));

const row = (overrides: Partial<StorePriceListOut> = {}): StorePriceListOut => ({
  id: "list-1",
  file_name: "Price 1.csv",
  file_size: 1200,
  status: "ready",
  items_count: 42,
  error_code: null,
  uploaded_at: "2026-12-21T10:00:00Z",
  processed_at: "2026-12-21T10:01:00Z",
  ...overrides,
});

describe("store price lists", () => {
  beforeEach(() => {
    vi.mocked(uploadPriceList).mockReset();
    vi.mocked(createStorePriceList).mockReset();
    vi.mocked(deleteStorePriceList).mockReset();
    vi.mocked(listStorePriceLists).mockReset();
    vi.mocked(replaceStorePriceListFile).mockReset();
  });

  it("maps stored price lists for the import table", async () => {
    vi.mocked(listStorePriceLists).mockResolvedValue({ items: [row()] });

    const lists = await loadPriceLists();

    expect(lists[0]).toMatchObject({
      id: "list-1",
      file_name: "Price 1.csv",
      file_size: 1200,
      items_count: 42,
      status: "ready",
      errorCode: null,
    });
  });

  it("uploads a new price list and a replacement file", async () => {
    vi.mocked(uploadPriceList).mockResolvedValue("upload-1");
    vi.mocked(createStorePriceList).mockResolvedValue(row({ status: "processing", items_count: 0 }));

    const created = await createPriceListFile(new File(["x"], "price.csv"));
    expect(createStorePriceList).toHaveBeenCalledWith("upload-1");
    expect(created.status).toBe("processing");

    vi.mocked(uploadPriceList).mockResolvedValue("upload-2");
    vi.mocked(replaceStorePriceListFile).mockResolvedValue(row({ file_name: "Price 2.csv" }));
    const replaced = await replacePriceListFile("list-1", new File(["y"], "Price 2.csv"));

    expect(replaceStorePriceListFile).toHaveBeenCalledWith("list-1", "upload-2");
    expect(replaced.file_name).toBe("Price 2.csv");
  });

  it("deletes a stored price list", async () => {
    vi.mocked(deleteStorePriceList).mockResolvedValue();
    await removePriceList("list-1");
    expect(deleteStorePriceList).toHaveBeenCalledWith("list-1");
  });
});
