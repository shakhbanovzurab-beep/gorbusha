import { describe, expect, it } from "vitest";

import { isOrderStatus, isPaymentStatus, ORDER_STATUS_LABELS, ORDER_STATUSES } from "./orders";

describe("supplier order statuses", () => {
  it("uses the same canonical names as the store side", () => {
    expect(ORDER_STATUSES.filter((item) => item.key !== "cancelled")).toEqual([
      { key: "sent", label: "Отправлен поставщику" },
      { key: "processing", label: "Подтверждён" },
      { key: "packed", label: "Собирается" },
      { key: "shipped", label: "В пути" },
      { key: "delivered", label: "Получен" },
    ]);
    expect(ORDER_STATUS_LABELS.shipped).toBe("В пути");
  });

  it("recognises live frames' status and payment values", () => {
    expect(isOrderStatus("packed")).toBe(true);
    expect(isOrderStatus("draft")).toBe(false);
    expect(isPaymentStatus("pending")).toBe(true);
    expect(isPaymentStatus("refunded")).toBe(false);
  });
});
