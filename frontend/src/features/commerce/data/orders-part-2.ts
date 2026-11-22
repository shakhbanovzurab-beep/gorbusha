import type { Order } from "../domain/orders";
import { item, minutesAgo, order } from "./orders-seed";

/** Shipped, delivered and cancelled orders. */
export const ORDERS_PART_TWO: Order[] = [
  order("ЗК-1039", "computerra", minutesAgo(1_720), "shipped", "paid", "transport", [
    item('Samsung Odyssey G7 27"', "SAM-ODG7-27", 4, 64_900),
    item("Logitech G502 X", "LOG-G502X", 6, 7_900),
  ]),
  order("ЗК-1038", "technomir", minutesAgo(1_980), "shipped", "paid", "courier", [
    item("iPad Air 11 M2", "APL-IPADAIR-M2", 5, 69_900),
    item("Apple Pencil Pro", "APL-PENCIL-PRO", 5, 13_900),
  ]),
  order("ЗК-1037", "gadget", minutesAgo(2_700), "shipped", "paid", "pickup", [
    item("GoPro Hero 12", "GOP-HERO12", 3, 44_900),
    item("SanDisk 256 ГБ", "SAN-256", 10, 2_900),
  ]),
  order("ЗК-1036", "electro", minutesAgo(3_100), "delivered", "paid", "transport", [
    item("Яндекс Станция Макс", "YND-STM", 10, 29_900),
    item("Умная лампа", "SMART-LAMP", 15, 3_900),
  ]),
  order("ЗК-1035", "laptop", minutesAgo(4_400), "delivered", "paid", "courier", [
    item("ASUS Zenbook 14 OLED", "ASU-ZB14", 4, 119_000),
    item("Сумка для ноутбука", "BAG-15", 4, 5_900),
  ]),
  order(
    "ЗК-1034",
    "mobila",
    minutesAgo(4_800),
    "delivered",
    "paid",
    "pickup",
    [item("Samsung Galaxy S24 Ultra", "SAM-S24U-512", 3, 129_000), item("Чехол прозрачный", "CASE-S24U", 3, 3_500)],
    "Клиент заберёт со склада после 18:00.",
  ),
  order(
    "ЗК-1033",
    "audio",
    minutesAgo(5_600),
    "cancelled",
    "pending",
    "courier",
    [item("Sonos Era 100", "SON-ERA100", 4, 32_900)],
    "Магазин отменил заказ: изменились условия поставки.",
  ),
  order("ЗК-1032", "smart", minutesAgo(6_200), "cancelled", "pending", "pickup", [
    item("DJI Mini 4 Pro", "DJI-MINI4PRO", 1, 99_900),
  ]),
  order("ЗК-1031", "digital", minutesAgo(7_100), "delivered", "paid", "transport", [
    item("Roborock S8", "ROB-S8", 5, 54_900),
    item("Мешки для пылесоса", "ROB-BAGS", 20, 990),
  ]),
];
