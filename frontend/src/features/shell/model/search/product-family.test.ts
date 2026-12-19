import { describe, expect, it } from "vitest";

import { productFamily } from "./product-family";

describe("productFamily", () => {
  it("collapses storage, colour and supplier variants of one model line", () => {
    expect(productFamily("iPad Pro 11 M5 256Gb Space Black Wi-Fi", "Apple")).toBe("ipad pro");
    expect(productFamily("iPad Pro 13 M5 512Gb Silver LTE", "Apple")).toBe("ipad pro");
    expect(productFamily("Apple iPad Air 11 M4 128Gb Blue Wi-Fi", "Apple")).toBe("ipad air");
    expect(productFamily("iPad 11 A16 128Gb Blue Wi-Fi", "Apple")).toBe("ipad 11");
  });

  it("keeps iPad and iPad Pro in separate families", () => {
    expect(productFamily("iPad", "Apple")).toBe("ipad");
    expect(productFamily("iPad Pro", "Apple")).toBe("ipad pro");
  });
});
