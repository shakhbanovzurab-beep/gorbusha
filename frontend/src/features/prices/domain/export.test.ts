import { describe, expect, it } from "vitest";

import { toCsv } from "./export";

describe("toCsv", () => {
  it("не даёт названию товара стать формулой в таблице магазина", () => {
    const csv = toCsv({
      headers: ["Товар", "Цена"],
      rows: [
        ['=HYPERLINK("http://evil.example";"iPhone")', 1000],
        ["iPhone 15; синий", -5],
      ],
    });

    expect(csv).toBe(
      '\uFEFFТовар;Цена\r\n"\'=HYPERLINK(""http://evil.example"";""iPhone"")";1000\r\n"iPhone 15; синий";-5',
    );
  });
});
