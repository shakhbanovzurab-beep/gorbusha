/** Категории трансляции: куда встала каждая модель поставщиков и как магазин это поправил. */

/** Кто выбрал категорию: дерево магазина, нейросеть, правило магазина или решение о товаре. */
export type ShelfOrigin = "tree" | "model" | "rule" | "store";

/** Одна модель во всех памятях, цветах и странах — одна строка и одно решение. */
export interface ShelfModel {
  subject: string;
  name: string;
  goods: number;
  /** Категории вариантов модели; пустая строка — без категории. */
  categories: string[];
  origin: ShelfOrigin;
  doubt: "nothing" | "several" | null;
  /** Правило «всё того же типа и бренда»; null — тип или бренд не определён. */
  line: string | null;
  lineGoods: number;
  /** Сработавшее правило магазина: о модели или обо всех похожих. */
  rule: string | null;
  unplaced: boolean;
}

/** Категория, которую раньше могла создать сама трансляция; своих товаров магазина в ней нет. */
export interface ShelfLeftover {
  id: string;
  name: string;
  goods: number;
}

export interface ShelfTotals {
  models: number;
  placed: number;
  unplaced: number;
}

const ORIGINS: Record<ShelfOrigin, string> = {
  tree: "по вашим категориям",
  model: "подобрал Leo",
  rule: "по вашему правилу",
  store: "выбрали вы",
};

/** Почему модель стоит там, где стоит, одной строкой под названием. */
export function placeReason(model: ShelfModel): string {
  if (model.unplaced) {
    return model.doubt === "several" ? "Подходят несколько категорий" : "Подходящей категории нет";
  }
  const names = model.categories.map((name) => name || "Без категории");
  return `${names.join(", ")} · ${ORIGINS[model.origin]}`;
}

/** Категория всей модели для выбора в списке; варианты в разных категориях одной не назовёшь. */
export function commonCategory(model: ShelfModel): string {
  return model.categories.length === 1 ? (model.categories[0] ?? "") : "";
}

/** Правка магазина уже есть — её можно снять и вернуть автоматическую раскладку. */
export const isCorrected = (model: ShelfModel): boolean => model.origin === "rule" || model.origin === "store";
