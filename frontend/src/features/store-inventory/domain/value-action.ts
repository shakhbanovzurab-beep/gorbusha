import type { StoreProduct } from "./product";

/** Что вводят в диалоге числа: подписи, предел и само изменение товара. */
export type ValueAction = {
  title: string;
  label: string;
  empty: string;
  invalid: string;
  max: number;
  done: string;
  failed: string;
  initial: (product: StoreProduct) => string;
  hint: (product: StoreProduct) => string;
  edit: (value: number) => { markupPercent: number } | { stock: number };
};

export const MARKUP_ACTION: ValueAction = {
  title: "Установить наценку",
  label: "Наценка от закупки, %",
  empty: "Укажите наценку",
  invalid: "Наценка должна быть числом от 0 до 10000",
  max: 10_000,
  done: "Наценка установлена",
  failed: "Не удалось установить наценку",
  initial: () => "",
  hint: () => "Цена реализации = закупка + указанная наценка.",
  edit: (value) => ({ markupPercent: value }),
};

export const STOCK_ACTION: ValueAction = {
  title: "Изменить остаток",
  label: "Новый остаток",
  empty: "Укажите остаток",
  invalid: "Остаток должен быть неотрицательным числом",
  max: Number.POSITIVE_INFINITY,
  done: "Остаток изменён",
  failed: "Не удалось изменить остаток",
  initial: (product) => String(product.supply?.ownUnits ?? product.stock),
  hint: (product) =>
    product.supply
      ? "Меняются только ваши единицы, остаток поставщика прибавляется к ним сам."
      : "Остаток товара станет указанным.",
  edit: (value) => ({ stock: Math.trunc(value) }),
};
