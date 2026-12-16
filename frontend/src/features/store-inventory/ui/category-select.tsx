"use client";

import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { categoryOptions } from "../domain/category-tree";
import type { ProductCategory } from "../model/categories";

const NO_CATEGORY = "__none__";

/** Выпадающий список категорий деревом: путь в названии помогает выбрать вложенную категорию. */
export function CategorySelect({
  id,
  value,
  categories,
  onChange,
}: {
  id: string;
  value: string;
  categories: ProductCategory[];
  onChange: (value: string) => void;
}) {
  const options = categoryOptions(categories);
  const match = options.find((item) => item.name.toLocaleLowerCase() === value.toLocaleLowerCase());
  const selected = value === "" ? NO_CATEGORY : (match?.name ?? value);

  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>Категория</Label>
      <Select value={selected} onValueChange={(next) => onChange(next === NO_CATEGORY ? "" : next)}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue placeholder="Без категории" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={NO_CATEGORY}>Без категории</SelectItem>
          {options.map((item) => (
            <SelectItem key={item.name} value={item.name}>
              {item.label}
            </SelectItem>
          ))}
          {value !== "" && match === undefined ? <SelectItem value={value}>{value}</SelectItem> : null}
        </SelectContent>
      </Select>
    </div>
  );
}
