"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { money } from "@/features/store-portal/domain/format";

import { priceRule, type SupplyGood } from "../domain/supply";

const MAX_MARKUP = 10_000;

/** Своя наценка товара в процентах от цены поставщика; пустое поле — общая наценка магазина. */
export function SupplyMarkupField({
  good,
  pending,
  onSave,
}: {
  good: SupplyGood;
  pending: boolean;
  onSave: (price: { markup_percent?: number }) => void;
}) {
  const saved = good.markup?.kind === "percent" ? String(good.markup.value) : "";
  const [value, setValue] = useState(saved);
  const id = `supply-markup-${good.sku}`;
  const parsed = Number(value);
  const valid = value.trim() === "" || (Number.isFinite(parsed) && parsed >= 0 && parsed <= MAX_MARKUP);
  const custom = good.markup !== null || good.fixedPrice !== null;
  const changed = value.trim() !== saved;

  return (
    <form
      className="flex flex-wrap items-center gap-2 border-t pt-3 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        if (valid && changed) onSave(value.trim() === "" ? {} : { markup_percent: parsed });
      }}
    >
      <Label htmlFor={id} className="text-muted-foreground text-xs">
        Своя наценка, %
      </Label>
      <Input
        id={id}
        type="number"
        inputMode="decimal"
        min={0}
        max={MAX_MARKUP}
        step="0.1"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        placeholder="Общая"
        aria-invalid={!valid}
        className="h-8 w-24"
      />
      {changed ? (
        <Button type="submit" size="sm" variant="outline" disabled={pending || !valid}>
          Сохранить
        </Button>
      ) : null}
      {custom && !changed ? (
        <Button type="button" size="sm" variant="ghost" disabled={pending} onClick={() => onSave({})}>
          Вернуть общую
        </Button>
      ) : null}
      <span className="ms-auto text-end text-xs">
        <span className="text-muted-foreground">{priceRule(good) ?? "Общая наценка"}: </span>
        <span className="font-medium tabular-nums">
          {good.retailPrice === null ? "нет цены" : money(good.retailPrice)}
        </span>
      </span>
    </form>
  );
}
