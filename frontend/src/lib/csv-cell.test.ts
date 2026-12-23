import { describe, expect, it } from "vitest";

import { csvCell } from "./csv-cell";

describe("csvCell", () => {
  it("keeps a company name that looks like a formula as text", () => {
    expect(csvCell('=HYPERLINK("https://evil.example","ООО")')).toBe(
      '"\'=HYPERLINK(""https://evil.example"",""ООО"")"',
    );
    expect(csvCell("@SUM(A1)")).toBe("'@SUM(A1)");
  });

  it("leaves numbers, phones and ordinary names as they are", () => {
    expect(csvCell(-12.5)).toBe("-12.5");
    expect(csvCell("+7 (999) 123-45-67")).toBe("+7 (999) 123-45-67");
    expect(csvCell("Склад; Москва")).toBe('"Склад; Москва"');
    expect(csvCell(null)).toBe("");
  });
});
