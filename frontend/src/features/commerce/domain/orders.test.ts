import { describe, expect, it } from "vitest";

import { ordersOfSource, type Order } from "./orders";

const order = (id: string, source: Order["source"]): Order => ({
  id,
  number: id,
  storeName: "Магазин",
  city: "Москва",
  contact: "Иван",
  phone: "+7 900 000-00-00",
  createdAt: 0,
  status: "sent",
  source,
  payment: "pending",
  delivery: "courier",
  items: [],
});

describe("ordersOfSource", () => {
  it("keeps only the chosen sales channel", () => {
    const orders = [order("1", "cabinet"), order("2", "api"), order("3", "cabinet")];

    expect(ordersOfSource(orders, "cabinet").map((item) => item.id)).toEqual(["1", "3"]);
    expect(ordersOfSource(orders, "api").map((item) => item.id)).toEqual(["2"]);
  });
});
