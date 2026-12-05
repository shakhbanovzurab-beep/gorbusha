import { describe, expect, it } from "vitest";

import { toXlsx } from "./xlsx";

const decode = (bytes: Uint8Array) => new TextDecoder().decode(bytes);

describe("the XLSX writer", () => {
  it("writes a zip package with a workbook and one sheet", () => {
    const file = toXlsx({
      headers: ["Товар", "Цена"],
      rows: [
        ["iPhone 15", 1000],
        ["AirPods <Pro>", 200],
      ],
    });
    const text = decode(file);

    expect(String.fromCharCode(...file.slice(0, 4))).toBe("PK\u0003\u0004");
    expect(text).toContain("xl/workbook.xml");
    expect(text).toContain("xl/worksheets/sheet1.xml");
    expect(text).toContain("iPhone 15");
    expect(text).toContain("AirPods &lt;Pro&gt;");
  });

  it("writes a large catalogue without spreading the whole sheet into one call", () => {
    const rows = Array.from({ length: 3000 }, (_, index) => [
      `SKU-${index}`,
      `Товар ${index}`,
      "Apple",
      "Смартфоны",
      "JP",
      "57 500 ₽",
    ]);

    const file = toXlsx({
      headers: ["Артикул", "Товар", "Бренд", "Категория", "Страна", "Продажа"],
      rows,
    });

    expect(file.length).toBeGreaterThan(100_000);
    expect(new TextDecoder().decode(file)).toContain("Товар 2999");
  });
});
