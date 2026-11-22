import type { SupplierProfile } from "../domain/supplier";

/**
 * The supplier directory of the shared ecosystem. The ids match the suppliers of the price lists, so a card
 * and the market rows always describe the same partner.
 */
export const SUPPLIER_DIRECTORY: SupplierProfile[] = [
  {
    id: "sup-techno",
    name: "ТехноЛайн",
    legalName: "ОсОО «ТехноЛайн»",
    city: "Москва",
    address: "Пресненская наб., 12",
    contact: "Азамат Ибраимов",
    phone: "+7 (495) 221-18-40",
    email: "sales@technoline.ru",
    specialization: "Apple и премиальная электроника",
    description:
      "Официальные поставки Apple и аксессуаров. Собственный склад в Москве, отгрузка в день заказа при наличии.",
    since: "2022-04-18",
    rating: 4.9,
    deliveryDays: 2,
    minOrder: 50_000,
    status: "verified",
    tags: ["Apple", "Смартфоны", "Ноутбуки"],
  },
  {
    id: "sup-smirnov",
    name: "Смирнов А. В.",
    legalName: "ИП Смирнов Алексей Викторович",
    city: "Санкт-Петербург",
    address: "Лиговский пр-т, 74",
    contact: "Алексей Смирнов",
    phone: "+7 (812) 445-09-17",
    email: "opt@smirnov-devices.ru",
    specialization: "Смартфоны и аксессуары",
    description: "Оптовые партии Samsung, Xiaomi и Honor. Работает и по предзаказу: фиксирует цену на день отгрузки.",
    since: "2021-09-02",
    rating: 4.7,
    deliveryDays: 3,
    minOrder: 30_000,
    status: "verified",
    tags: ["Samsung", "Xiaomi", "Предзаказ"],
  },
  {
    id: "sup-global",
    name: "Global Devices",
    legalName: "Global Devices LLC",
    city: "Москва",
    address: "Ленинградский пр-т, 36, стр. 2",
    contact: "Мария Ким",
    phone: "+7 (495) 780-33-25",
    email: "hello@globaldevices.ru",
    specialization: "Импорт электроники и умного дома",
    description:
      "Импортёр ноутбуков, аудио и устройств умного дома. Прозрачные остатки и единый прайс на складе в Москве.",
    since: "2020-11-16",
    rating: 4.8,
    deliveryDays: 5,
    minOrder: 100_000,
    status: "verified",
    tags: ["Ноутбуки", "Аудио", "Умный дом"],
  },
];

export const supplierById = (id: string) => SUPPLIER_DIRECTORY.find((supplier) => supplier.id === id);

export const SUPPLIER_CITIES = [...new Set(SUPPLIER_DIRECTORY.map((supplier) => supplier.city))].sort((left, right) =>
  left.localeCompare(right, "ru"),
);
