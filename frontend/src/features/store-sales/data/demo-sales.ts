import type { SaleChannel, SaleItem, SaleStatus, StoreSale } from "../domain/sale";

const PRODUCTS = [
  { sku: "APL-IP15-128-BLK", name: "Apple iPhone 15 128 ГБ", price: 79_990, cost: 68_400 },
  { sku: "SAM-S24-256", name: "Samsung Galaxy S24 256 ГБ", price: 69_990, cost: 59_000 },
  { sku: "XIA-14-512", name: "Xiaomi 14 512 ГБ", price: 54_990, cost: 46_000 },
  { sku: "APL-MBA-M3", name: "MacBook Air 13 M3", price: 119_990, cost: 104_000 },
  { sku: "APL-APP2", name: "AirPods Pro 2", price: 24_990, cost: 19_800 },
  { sku: "DYV-V15", name: "Dyson V15 Detect", price: 64_990, cost: 53_000 },
  { sku: "SNY-PS5", name: "PlayStation 5 Slim", price: 62_990, cost: 52_000 },
  { sku: "APL-IPA-M2", name: "iPad Air 11 M2", price: 69_990, cost: 59_000 },
  { sku: "APL-AW9", name: "Apple Watch Series 9", price: 39_990, cost: 33_000 },
  { sku: "JBL-CH5", name: "JBL Charge 5", price: 12_990, cost: 9_400 },
];

const CUSTOMERS = [
  "ТехноМир",
  "ИП Петров",
  "Маркет 24",
  "Анна Смирнова",
  "Цифра",
  "Гаджет-Сити",
  "ООО Ромашка",
  "Магомед Алиев",
  "Сеть Домо",
  "Ирина Ким",
];

const CHANNELS: SaleChannel[] = ["telegram", "telegram", "site", "telegram", "retail", "api", "telegram", "site"];

const at = (index: number) => Date.now() - (index % 30) * 86_400_000 - ((index * 5) % 18) * 3_600_000;

const statusOf = (index: number): SaleStatus => {
  if (index > 0 && index % 13 === 6) return "refunded";
  if (index > 0 && index % 9 === 4) return "pending";
  return "paid";
};

const itemsOf = (index: number): SaleItem[] => {
  const first = PRODUCTS[(index * 3) % PRODUCTS.length];
  const second = PRODUCTS[(index * 5 + 2) % PRODUCTS.length];
  const lines: SaleItem[] = [
    { sku: first.sku, name: first.name, quantity: index % 4 === 0 ? 2 : 1, price: first.price, cost: first.cost },
  ];
  if (index % 3 !== 0) {
    lines.push({
      sku: second.sku,
      name: second.name,
      quantity: 1,
      price: second.price,
      cost: second.cost,
    });
  }
  return lines;
};

const build = (index: number, at: number): StoreSale => {
  const channel = CHANNELS[index % CHANNELS.length];
  return {
    id: `sale-${index}`,
    number: `ПР-${(2_340 - index).toString().padStart(4, "0")}`,
    at,
    channel,
    customer: CUSTOMERS[(index * 4) % CUSTOMERS.length],
    items: itemsOf(index),
    status: statusOf(index),
    botUsername: channel === "telegram" ? "tehnomir_sales_bot" : undefined,
    manager: channel === "retail" ? ["Ирина", "Артём", "Марина"][index % 3] : undefined,
  };
};

/** Двадцать шесть продаж магазина за последние 30 дней; большинство — из Telegram-бота. */
export const DEMO_SALES: StoreSale[] = Array.from({ length: 26 }, (_, index) => build(index, at(index))).toSorted(
  (left, right) => right.at - left.at,
);
