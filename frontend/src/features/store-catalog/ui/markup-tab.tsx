"use client";

import { useState } from "react";

import { Percent, Save, Wallet } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";

import type { StoreMarkup, StoreMarkupKind } from "../domain/markup";
import { priceWithMarkup } from "../domain/markup";
import { useSaveStoreMarkup, useStoreMarkup } from "../model/markup";

const SAMPLE = 10_000;

/** The store's markup over purchase prices: a share or a fixed sum, applied to the market and Telegram. */
export function StoreMarkupTab() {
  const markup = useStoreMarkup();
  if (markup.isPending) return <Skeleton className="h-64 w-full" />;
  const current = markup.data ?? { kind: "percent" as const, value: 0 };
  return <MarkupForm key={`${current.kind}:${current.value}`} initial={current} />;
}

function MarkupForm({ initial }: { initial: StoreMarkup }) {
  const save = useSaveStoreMarkup();
  const [kind, setKind] = useState<StoreMarkupKind>(initial.kind);
  const [value, setValue] = useState(String(initial.value));

  const parsed = Number(value);
  const numeric = Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
  const preview = priceWithMarkup(SAMPLE, { kind, value: numeric });

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-5">
      <section className="flex flex-col gap-1">
        <h2 className="font-semibold text-lg">Наценка магазина</h2>
        <p className="text-muted-foreground text-sm">
          Наценка применяется к закупочной цене поставщика в каталоге, в выгрузках и в витрине Telegram. Если у
          товара задана своя розничная цена в «Моих товарах», она важнее.
        </p>
      </section>

      <div className="grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-2">
        <div className="flex flex-col gap-2">
          <Label>Способ</Label>
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
            <button
              type="button"
              onClick={() => setKind("percent")}
              aria-pressed={kind === "percent"}
              className={
                kind === "percent"
                  ? "flex items-center justify-center gap-1.5 rounded-md bg-background px-2 py-1.5 font-medium text-sm shadow-xs"
                  : "flex items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-muted-foreground text-sm"
              }
            >
              <Percent className="size-4" />
              Процент
            </button>
            <button
              type="button"
              onClick={() => setKind("fixed")}
              aria-pressed={kind === "fixed"}
              className={
                kind === "fixed"
                  ? "flex items-center justify-center gap-1.5 rounded-md bg-background px-2 py-1.5 font-medium text-sm shadow-xs"
                  : "flex items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-muted-foreground text-sm"
              }
            >
              <Wallet className="size-4" />
              Фикс
            </button>
          </div>
        </div>

        <label className="flex flex-col gap-2">
          <Label htmlFor="store-markup-value">{kind === "percent" ? "Наценка, %" : "Наценка, ₽"}</Label>
          <Input
            id="store-markup-value"
            type="number"
            min={0}
            step={kind === "percent" ? "0.1" : "1"}
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-muted/30 p-4">
        <div className="text-sm">
          <p className="text-muted-foreground text-xs">Пример при закупке 10 000 ₽</p>
          <p className="font-semibold text-lg tabular-nums">{preview.toLocaleString("ru-RU")} ₽</p>
        </div>
        <Button
          type="button"
          onClick={() =>
            save.mutate(
              { kind, value: numeric },
              {
                onSuccess: () => toast.success("Наценка сохранена"),
                onError: () => toast.error("Не удалось сохранить наценку"),
              },
            )
          }
          disabled={save.isPending}
        >
          <Save />
          Сохранить
        </Button>
      </div>
    </div>
  );
}
