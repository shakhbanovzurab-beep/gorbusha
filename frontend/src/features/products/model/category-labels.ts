import type { ProductCategory } from "@/features/prices/domain/categories";

/** The owner's names of the catalogue categories, in the cabinet's language. */
export const CATEGORY_LABELS: Record<ProductCategory, string> = {
  phones: "Смартфоны",
  laptops: "Ноутбуки",
  wearables: "Часы и браслеты",
  tablets: "Планшеты",
  glasses: "Очки",
  audio: "Аудио",
  desktops: "Десктопы",
  accessories: "Аксессуары",
  vr: "VR-гарнитуры",
  smartHome: "Умный дом",
};
