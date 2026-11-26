"use client";

import { useState } from "react";

import { cn } from "cn";
import { Loader2, TriangleAlert } from "lucide-react";
import { toast } from "sonner";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { catalogCategoryCode, productCategoryOf } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";

import { updateCatalogProduct } from "../model/catalog-api";
import { setProductOverride } from "../model/markup-api";
import { money } from "./format";

const CELL =
  "h-9 w-full rounded-md bg-transparent px-2 text-sm outline-none focus:bg-background focus:ring-2 focus:ring-ring/40";
const HEAD = "px-2 py-2 text-start font-medium text-muted-foreground text-xs uppercase tracking-wide";
const NUMBER = "text-end tabular-nums";

/** The catalogue as an editable sheet: no paging, every column of a product saved on leaving a cell. */
export function CatalogExcel({
  rows,
  onRowUpdated,
}: {
  rows: CatalogRow[];
  onRowUpdated: (row: CatalogRow, previousKey?: string) => void;
}) {
  const [saving, setSaving] = useState<Set<string>>(new Set());
  const [broken, setBroken] = useState<Set<string>>(new Set());

  const save = (key: string, work: () => Promise<CatalogRow>) => {
    setSaving((current) => new Set(current).add(key));
    setBroken((current) => {
      const next = new Set(current);
      next.delete(key);
      return next;
    });
    void work()
      .then((row) => onRowUpdated(row, key))
      .catch(() => {
        setBroken((current) => new Set(current).add(key));
        toast.error("Не удалось сохранить изменения", { description: "Проверьте значение и попробуйте ещё раз." });
      })
      .finally(() =>
        setSaving((current) => {
          const next = new Set(current);
          next.delete(key);
          return next;
        }),
      );
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-auto rounded-xl border bg-card">
        <table className="w-full min-w-[1240px] border-collapse text-sm">
          <thead className="sticky top-0 z-10 bg-muted/60 backdrop-blur">
            <tr className="border-b">
              <th className={cn(HEAD, "w-12 text-end")}>#</th>
              <th className={HEAD}>Название</th>
              <th className={cn(HEAD, "w-36")}>Бренд</th>
              <th className={cn(HEAD, "w-40")}>Категория</th>
              <th className={cn(HEAD, "w-28")}>Память</th>
              <th className={cn(HEAD, "w-28")}>Цвет</th>
              <th className={cn(HEAD, NUMBER, "w-28")}>Закупка</th>
              <th className={cn(HEAD, NUMBER, "w-28")}>Наценка, %</th>
              <th className={cn(HEAD, NUMBER, "w-32")}>Цена продажи</th>
              <th className={cn(HEAD, NUMBER, "w-28")}>Маржа</th>
              <th className={cn(HEAD, NUMBER, "w-24")}>Остаток</th>
              <th className={cn(HEAD, NUMBER, "w-24")}>Предл.</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => {
              const key = row.product.key;
              return (
                <tr key={key} className="border-b last:border-0 odd:bg-muted/20 hover:bg-muted/40">
                  <td className="px-2 text-end align-middle text-muted-foreground text-xs tabular-nums">
                    <SaveMark index={index + 1} saving={saving.has(key)} broken={broken.has(key)} />
                  </td>
                  <td className="min-w-64 px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.name}
                      value={row.product.name}
                      label={`Название: ${row.product.name}`}
                      maxLength={300}
                      bold
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { name: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.brand}
                      value={row.product.brand}
                      label={`Бренд: ${row.product.name}`}
                      maxLength={120}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { brand: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <select
                      value={catalogCategoryCode(row.product.category)}
                      aria-label={`Категория: ${row.product.name}`}
                      onChange={(event) =>
                        save(key, () =>
                          updateCatalogProduct(key, {
                            category: productCategoryOf(event.target.value),
                          }),
                        )
                      }
                      className={cn(CELL, "cursor-pointer")}
                    >
                      {Object.entries(CATEGORY_LABELS).map(([code, label]) => (
                        <option key={code} value={code}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.storage ?? ""}
                      value={row.product.storage ?? ""}
                      label={`Память: ${row.product.name}`}
                      maxLength={32}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { storage: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <EditableText
                      key={row.product.color ?? ""}
                      value={row.product.color ?? ""}
                      label={`Цвет: ${row.product.name}`}
                      maxLength={60}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { color: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <MoneyCell
                      key={row.purchase}
                      value={row.purchase}
                      label={`Закупка: ${row.product.name}`}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { purchase: value }))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <MarkupCell
                      key={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
                      value={row.markup.kind === "percent" ? row.markup.value : row.markupPercent}
                      label={`Наценка, %: ${row.product.name}`}
                      onCommit={(value) => save(key, () => setProductOverride(key, "percent", value))}
                    />
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <MoneyCell
                      key={row.sale}
                      value={row.sale}
                      label={`Цена продажи: ${row.product.name}`}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { sale: value }))}
                    />
                  </td>
                  <td
                    className={cn(
                      NUMBER,
                      "px-2",
                      row.margin >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-destructive",
                    )}
                  >
                    {row.margin >= 0 ? "+" : ""}
                    {money(row.margin)}
                  </td>
                  <td className="px-1 py-1 align-middle">
                    <StockCell
                      key={row.stock ?? "none"}
                      value={row.stock}
                      label={`Остаток: ${row.product.name}`}
                      onCommit={(value) => save(key, () => updateCatalogProduct(key, { stock: value }))}
                    />
                  </td>
                  <td className={cn(NUMBER, "px-2 text-muted-foreground")}>{row.offersCount}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-muted-foreground text-xs">
        Показаны все найденные товары, без страниц. Правьте ячейку и уходите из неё (или Enter) — изменение сохранится.
        Название и бренд меняют ключ товара: если такой уже есть, правка не примется. Цена продажи хранится как
        фиксированная наценка товара и переживает следующий импорт.
      </p>
    </div>
  );
}

/** The row's number, or what is happening with its last edit. */
function SaveMark({ index, saving, broken }: { index: number; saving: boolean; broken: boolean }) {
  if (saving) return <Loader2 className="ms-auto size-3.5 animate-spin" aria-label="Сохраняется" />;
  if (broken) return <TriangleAlert className="ms-auto size-3.5 text-destructive" aria-label="Не сохранено" />;
  return <>{index}</>;
}

/** A text cell: saving on blur or Enter, and not on every keystroke. */
function EditableText({
  value,
  label,
  maxLength,
  bold = false,
  onCommit,
}: {
  value: string;
  label: string;
  maxLength: number;
  bold?: boolean;
  onCommit: (value: string) => void;
}) {
  const [draft, setDraft] = useState(value);

  const commit = () => {
    if (draft.trim() === value.trim()) return;
    onCommit(draft.trim());
  };

  return (
    <input
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter" && !event.nativeEvent.isComposing) event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(value);
          event.currentTarget.blur();
        }
      }}
      maxLength={maxLength}
      aria-label={label}
      className={cn(CELL, bold && "font-medium")}
    />
  );
}

/** A price cell: roubles with kopecks, committed on blur or Enter. */
function MoneyCell({ value, label, onCommit }: { value: number; label: string; onCommit: (value: number) => void }) {
  const [draft, setDraft] = useState(String(round2(value)));

  const commit = () => {
    const parsed = Number(draft.replace(",", "."));
    if (!Number.isFinite(parsed) || parsed < 0) {
      setDraft(String(round2(value)));
      return;
    }
    if (round2(parsed) === round2(value)) return;
    onCommit(round2(parsed));
  };

  return (
    <input
      type="number"
      inputMode="decimal"
      min={0}
      step="0.01"
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(String(round2(value)));
          event.currentTarget.blur();
        }
      }}
      aria-label={label}
      className={cn(CELL, "text-end tabular-nums")}
    />
  );
}

/** A percentage cell: a number, committed on blur or Enter. */
function MarkupCell({ value, label, onCommit }: { value: number; label: string; onCommit: (value: number) => void }) {
  const [draft, setDraft] = useState(String(round2(value)));

  const commit = () => {
    const parsed = Number(draft.replace(",", "."));
    if (!Number.isFinite(parsed) || parsed < 0) {
      setDraft(String(round2(value)));
      return;
    }
    if (round2(parsed) === round2(value)) return;
    onCommit(parsed);
  };

  return (
    <input
      type="number"
      inputMode="decimal"
      min={0}
      step="0.1"
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(String(round2(value)));
          event.currentTarget.blur();
        }
      }}
      aria-label={label}
      className={cn(CELL, "text-end tabular-nums")}
    />
  );
}

/** A stock cell: a whole quantity, an empty value leaves the stock unknown. */
function StockCell({
  value,
  label,
  onCommit,
}: {
  value: number | null;
  label: string;
  onCommit: (value: number) => void;
}) {
  const [draft, setDraft] = useState(value === null ? "" : String(value));

  const commit = () => {
    if (draft.trim() === "") {
      if (value !== null) setDraft(String(value));
      return;
    }
    const parsed = Number(draft);
    if (!Number.isInteger(parsed) || parsed < 0) {
      setDraft(value === null ? "" : String(value));
      return;
    }
    if (parsed === value) return;
    onCommit(parsed);
  };

  return (
    <input
      type="number"
      inputMode="numeric"
      min={0}
      step="1"
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setDraft(value === null ? "" : String(value));
          event.currentTarget.blur();
        }
      }}
      aria-label={label}
      className={cn(CELL, "text-end tabular-nums")}
    />
  );
}

const round2 = (value: number) => Math.round(value * 100) / 100;
