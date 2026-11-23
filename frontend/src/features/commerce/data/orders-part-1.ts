import type { Order } from "../domain/orders";
import { item, minutesAgo, order } from "./orders-seed";

/** The newest half of the incoming order queue. */
export const ORDERS_PART_ONE: Order[] = [
  order("ЗК-1048", "technomir", minutesAgo(25), "sent", "pending", "courier", [
    item("iPhone 15 Pro 256 ГБ", "APL-15P-256", 4, 109_000),
    item("Чехол MagSafe", "APL-CASE-MSAFE", 8, 4_500),
    item("AirPods Pro 2", "APL-APP2", 3, 24_900),
  ]),
  order("ЗК-1047", "gadget", minutesAgo(55), "sent", "paid", "pickup", [
    item("Samsung Galaxy S24 Ultra", "SAM-S24U-512", 2, 129_000),
    item("Galaxy Buds2 Pro", "SAM-BUDS2P", 2, 19_900),
  ]),
  order("ЗК-1046", "mobila", minutesAgo(80), "sent", "pending", "transport", [
    item("Xiaomi 14 512 ГБ", "XIA-14-512", 5, 69_900),
    item("Redmi Watch 4", "XIA-RW4", 5, 11_900),
  ]),
  order("ЗК-1045", "digital", minutesAgo(130), "sent", "paid", "courier", [
    item("Anker PowerCore 20000", "ANK-PC20", 20, 3_900),
    item("Кабель USB-C 2 м", "CAB-USBC-2", 30, 1_200),
  ]),
  order("ЗК-1044", "electro", minutesAgo(190), "processing", "paid", "transport", [
    item("LG OLED55 C4", "LG-OLED55-C4", 2, 139_000),
    item("Dyson V15 Detect", "DYS-V15", 2, 64_900),
  ]),
  order("ЗК-1043", "laptop", minutesAgo(250), "processing", "paid", "pickup", [
    item("MacBook Air 13 M3", "APL-MBA-M3", 3, 149_000),
    item("Logitech MX Master 3S", "LOG-MX3S", 3, 10_900),
  ]),
  order("ЗК-1042", "smart", minutesAgo(320), "processing", "pending", "courier", [
    item("PlayStation 5 Slim", "SON-PS5-SLIM", 2, 74_900),
    item("DualSense White", "SON-DS-WHT", 2, 9_900),
  ]),
  order("ЗК-1041", "audio", minutesAgo(390), "packed", "paid", "courier", [
    item("Sony WH-1000XM5", "SON-WH1000XM5", 6, 34_900),
    item("JBL Charge 5", "JBL-CH5", 4, 13_900),
  ]),
  order(
    "ЗК-1040",
    "hub",
    minutesAgo(1_560),
    "packed",
    "pending",
    "transport",
    [item("Kindle Paperwhite 12", "AMA-KPW12", 10, 17_900), item("Huawei Watch GT4", "HUA-WGT4", 8, 24_900)],
    "Упаковать по 2 штуки в коробку.",
  ),
];
