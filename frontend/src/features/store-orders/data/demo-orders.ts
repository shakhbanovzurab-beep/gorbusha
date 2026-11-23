import type {
  StoreDeliveryKind,
  StoreOrder,
  StoreOrderItem,
  StoreOrderStatus,
  StorePaymentStatus,
} from "../domain/order";

const now = Date.now();
const daysAgo = (days: number) => now - days * 86_400_000;
const hoursAgo = (hours: number) => now - hours * 3_600_000;
const inDays = (days: number) => now + days * 86_400_000;

const item = (name: string, sku: string, quantity: number, price: number): StoreOrderItem => ({
  id: sku,
  name,
  sku,
  quantity,
  price,
});

const order = (
  number: string,
  supplierId: string,
  supplierName: string,
  createdAt: number,
  status: StoreOrderStatus,
  payment: StorePaymentStatus,
  delivery: StoreDeliveryKind,
  items: StoreOrderItem[],
  expectedAt: number | null,
  comment?: string,
): StoreOrder => ({
  id: number,
  number,
  supplierId,
  supplierName,
  createdAt,
  expectedAt,
  status,
  payment,
  delivery,
  items,
  comment,
});

/** The shop's purchase orders across its suppliers, newest first. */
export const DEMO_STORE_ORDERS: StoreOrder[] = [
  order(
    "ЗК-2048",
    "sup-techno",
    "ТехноЛайн",
    hoursAgo(0.7),
    "sent",
    "pending",
    "courier",
    [item("iPhone 15 Pro 256 ГБ", "APL-15P-256", 4, 109_000), item("AirPods Pro 2", "APL-APP2", 3, 24_900)],
    inDays(2),
    "Нужны чехлы MagSafe к каждому телефону, если есть в наличии.",
  ),
  order(
    "ЗК-2047",
    "sup-smirnov",
    "Смирнов А. В.",
    daysAgo(3),
    "processing",
    "paid",
    "transport",
    [item("Samsung Galaxy S24 Ultra", "SAM-S24U-512", 5, 129_000), item("Galaxy Buds2 Pro", "SAM-BUDS2P", 5, 19_900)],
    inDays(2),
  ),
  order(
    "ЗК-2046",
    "sup-global",
    "Global Devices",
    daysAgo(5),
    "shipped",
    "paid",
    "transport",
    [item("LG OLED55 C4", "LG-OLED55-C4", 2, 139_000), item("Dyson V15 Detect", "DYS-V15", 2, 64_900)],
    inDays(1),
  ),
  order(
    "ЗК-2045",
    "sup-techno",
    "ТехноЛайн",
    daysAgo(8),
    "delivered",
    "paid",
    "courier",
    [item("MacBook Air 13 M3", "APL-MBA-M3", 2, 149_000), item("Magic Mouse", "APL-MM", 4, 7_900)],
    daysAgo(6),
  ),
  order(
    "ЗК-2044",
    "sup-smirnov",
    "Смирнов А. В.",
    daysAgo(12),
    "delivered",
    "paid",
    "pickup",
    [item("Xiaomi 14 512 ГБ", "XIA-14-512", 10, 69_900), item("Redmi Watch 4", "XIA-RW4", 10, 11_900)],
    daysAgo(9),
  ),
  order(
    "ЗК-2043",
    "sup-global",
    "Global Devices",
    daysAgo(16),
    "cancelled",
    "pending",
    "transport",
    [item("Sony WH-1000XM5", "SON-WH1000XM5", 6, 34_900)],
    null,
    "Отменили: поставщик не подтвердил партию в срок.",
  ),
  order(
    "ЗК-2042",
    "sup-smirnov",
    "Смирнов А. В.",
    daysAgo(2),
    "shipped",
    "paid",
    "courier",
    [item("GoPro Hero 12", "GOP-HERO12", 3, 44_900), item("SanDisk 256 ГБ", "SAN-256", 10, 2_900)],
    inDays(1),
  ),
  order(
    "ЗК-2041",
    "sup-global",
    "Global Devices",
    daysAgo(20),
    "delivered",
    "paid",
    "pickup",
    [item("Roborock S8", "ROB-S8", 4, 54_900), item("Мешки для пылесоса", "ROB-BAGS", 20, 990)],
    daysAgo(16),
  ),
  order(
    "ЗК-2040",
    "sup-techno",
    "ТехноЛайн",
    hoursAgo(2),
    "draft",
    "pending",
    "courier",
    [item("iPad Air 11 M2", "APL-IPADAIR-M2", 2, 69_900), item("Apple Pencil Pro", "APL-PENCIL-PRO", 2, 13_900)],
    null,
  ),
];

/** The number of the next order; the seed keeps it above every demo order. */
export const NEXT_ORDER_NUMBER = 2049;
