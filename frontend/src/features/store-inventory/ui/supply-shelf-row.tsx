"use client";

import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { integer } from "@/features/store-portal/domain/format";

import { categoryOptions } from "../domain/category-tree";
import { commonCategory, isCorrected, placeReason, type ShelfModel } from "../domain/supply-shelf";
import type { ProductCategory } from "../model/categories";
import { useShelfMove } from "../model/use-supply-shelf";

const NO_CATEGORY = "__none__";

/** Одна модель и её категория: правка сразу действует на все её памяти, цвета и будущие поставки. */
export function SupplyShelfRow({ model, categories }: { model: ShelfModel; categories: ProductCategory[] }) {
  const move = useShelfMove();
  const current = categories.find((item) => item.name === commonCategory(model));
  const options = categoryOptions(categories);
  const idOf = new Map(categories.map((item) => [item.name, item.id]));
  const { line, rule } = model;
  // Распространяем только выбор самого магазина: точная категория одной модели остальным не подходит.
  const spreads =
    isCorrected(model) && line !== null && line !== rule && current !== undefined && model.lineGoods > model.goods;

  return (
    <li className="flex flex-col gap-2 rounded-lg border p-3 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0 flex-1">
        <p className="break-words font-medium text-sm">{model.name}</p>
        <p className="text-muted-foreground text-xs tabular-nums">
          {placeReason(model)}
          {model.goods > 1 ? ` · вариантов: ${integer(model.goods)}` : ""}
        </p>
      </div>
      <div className="flex shrink-0 flex-col gap-1 sm:w-72">
        <Select
          value={current?.name ?? (model.unplaced || model.categories.length > 1 ? "" : NO_CATEGORY)}
          disabled={move.isPending}
          onValueChange={(name) => move.mutate({ subjects: [model.subject], category_id: idOf.get(name) ?? null })}
        >
          <SelectTrigger className="w-full" aria-label={`Категория: ${model.name}`}>
            <SelectValue placeholder="Выберите категорию" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NO_CATEGORY}>Без категории</SelectItem>
            {options.map((item) => (
              <SelectItem key={item.name} value={item.name}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {spreads ? (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            className="justify-start"
            disabled={move.isPending}
            onClick={() => move.mutate({ subjects: [line], category_id: current.id })}
          >
            Ко всем того же типа и бренда: {integer(model.lineGoods)}
          </Button>
        ) : null}
        {isCorrected(model) ? (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            className="justify-start"
            disabled={move.isPending}
            onClick={() => move.mutate({ subjects: [rule ?? model.subject], automatic: true })}
          >
            {rule !== null && rule === line ? "Вернуть автоматически весь тип и бренд" : "Вернуть автоматически"}
          </Button>
        ) : null}
      </div>
    </li>
  );
}
