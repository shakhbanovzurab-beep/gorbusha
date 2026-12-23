import { describe, expect, it } from "vitest";

import {
  FILTER_STATUSES,
  filterCount,
  isStoreOrderStatus,
  isStorePaymentStatus,
  STORE_ORDER_FILTERS,
  STORE_ORDER_STATUS_LABELS,
  STORE_ORDER_STATUSES,
} from "./order";

describe("store order statuses", () => {
  it("shows the canonical route names in order", () => {
    expect(STORE_ORDER_STATUSES.filter((item) => item.key !== "draft" && item.key !== "cancelled")).toEqual([
      { key: "sent", label: "Отправлен поставщику" },
      { key: "processing", label: "Подтверждён" },
      { key: "packed", label: "Собирается" },
      { key: "shipped", label: "В пути" },
      { key: "delivered", label: "Получен" },
    ]);
    expect(STORE_ORDER_STATUS_LABELS.packed).toBe("Собирается");
  });

  it("recognises live frames' status and payment values", () => {
    expect(isStoreOrderStatus("processing")).toBe(true);
    expect(isStoreOrderStatus("unknown")).toBe(false);
    expect(isStorePaymentStatus("paid")).toBe(true);
    expect(isStorePaymentStatus(null)).toBe(false);
  });
});

describe("purchase tabs", () => {
  const counts = { sent: 1, processing: 2, packed: 4, shipped: 8, delivered: 16, cancelled: 32 };

  it("puts every sent status on exactly one tab", () => {
    const tabs = Object.values(FILTER_STATUSES).flat();
    expect(tabs.toSorted()).toEqual(Object.keys(counts).toSorted());
  });

  it("counts the whole history, drafts included, without the loaded rows", () => {
    const numbers = STORE_ORDER_FILTERS.map(({ key }) => [key, filterCount(counts, 3, key)]);
    expect(Object.fromEntries(numbers)).toEqual({ all: 66, draft: 3, active: 7, shipped: 8, done: 48 });
  });
});
