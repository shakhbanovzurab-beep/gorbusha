import { describe, expect, it } from "vitest";

import { kindOfPriceFile } from "./contracts";

describe("kindOfPriceFile", () => {
  it("reads the kind from the vendor's filename", () => {
    expect(kindOfPriceFile("Price - List 16.11.26.xlsx")).toBe("price");
    expect(kindOfPriceFile("ПРЕДЗАКАЗ 16.11.xlsx")).toBe("preorder");
    expect(kindOfPriceFile("в наличии 16.11.xlsx")).toBe("stock");
    expect(kindOfPriceFile("stock.csv")).toBe("stock");
  });
});
