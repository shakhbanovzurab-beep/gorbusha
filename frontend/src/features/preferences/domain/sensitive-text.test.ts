import { describe, expect, it } from "vitest";

import { hasSensitiveText, maskDigits, sensitiveSpans } from "./sensitive-text";

const hidden = (text: string) => sensitiveSpans(text).map(([start, end]) => text.slice(start, end));

describe("sensitiveSpans", () => {
  it("hides a whole amount with its thousands separators and currency", () => {
    expect(hidden("125 400 ₽")).toEqual(["125 400 ₽"]);
    expect(hidden("Итого: 125\u00a0400,50\u00a0₽")).toEqual(["125\u00a0400,50\u00a0₽"]);
    expect(hidden("$1,299.00 total")).toEqual(["$1,299.00"]);
  });

  it("hides signed percentages", () => {
    expect(hidden("+18.5%")).toEqual(["+18.5%"]);
    expect(hidden("−3,2 % за неделю")).toEqual(["−3,2 %"]);
  });

  it("hides only the number of an order and leaves the words readable", () => {
    expect(hidden("Заказ №12345")).toEqual(["12345"]);
    expect(hidden("Выручка за 30 дней")).toEqual(["30"]);
  });

  it("hides dates, times and identifiers with digits", () => {
    expect(hidden("21.12.2026 14:05")).toEqual(["21.12.2026 14:05"]);
    expect(hidden("ORD-2024-0042 shipped")).toEqual(["ORD-2024-0042"]);
    expect(hidden('{"id": 42, "sku": "A1B2"}')).toEqual(["42", "A1B2"]);
  });

  it("finds digits of other scripts", () => {
    expect(hidden("الطلب ١٢٣٤")).toEqual(["١٢٣٤"]);
    expect(hidden("कुल ४५६")).toEqual(["४५६"]);
  });

  it("leaves text without digits alone", () => {
    expect(hidden("Каталог поставщиков")).toEqual([]);
    expect(hasSensitiveText("Продажи")).toBe(false);
  });

  it("returns sorted spans that never overlap", () => {
    const text = "Q4 2026: +12% (ID a1-b2), 3 000 ₽ / 4 шт.";
    const spans = sensitiveSpans(text);
    for (let index = 1; index < spans.length; index += 1) {
      expect(spans[index][0]).toBeGreaterThan(spans[index - 1][1] - 1);
    }
    expect(spans.every(([start, end]) => start < end)).toBe(true);
  });
});

describe("maskDigits", () => {
  it("replaces every digit and keeps the rest", () => {
    expect(maskDigits("Заказ №12345 на 9 900 ₽")).toBe("Заказ №••••• на • ••• ₽");
  });
});
