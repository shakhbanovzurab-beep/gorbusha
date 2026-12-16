import { describe, expect, it } from "vitest";

import { isStoreOrderStatus, isStorePaymentStatus, STORE_ORDER_STATUS_LABELS, STORE_ORDER_STATUSES } from "./order";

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
