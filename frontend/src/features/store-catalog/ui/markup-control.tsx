"use client";

import { useState } from "react";

import { Percent, Save, Wallet } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";

import type { StoreMarkup, StoreMarkupKind } from "../domain/markup";
import { markupLabel, priceWithMarkup } from "../domain/markup";
import { useSaveStoreMarkup, useStoreMarkup } from "../model/markup";

const SAMPLE = 10_000;

/** The store's markup, opened from the catalogue toolbar and applied to its prices immediately. */
export function StoreMarkupControl() {
  const [open, setOpen] = useState(false);
  const markup = useStoreMarkup();
  const current = markup.data ?? { kind: "percent" as const, value: 0 };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button type="button" variant="outline" size="sm" onClick={() => setOpen(true)}>
        <Percent />
        Наценка · {markupLabel(current)}
      </Button>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Наценка магазина</DialogTitle>
          <DialogDescription>
            Применяется к товарам без индивидуальной наценки в каталоге, «Моих товарах», выгрузках и витрине Telegram.
            Индивидуальная наценка из массового редактирования и заданная розничная цена важнее общей.
          </DialogDescription>
        </DialogHeader>
        {markup.isPending ? (
          <Skeleton className="h-64 w-full" />
        ) : (
          <MarkupForm key={`${current.kind}:${current.value}`} initial={current} onSaved={() => setOpen(false)} />
        )}
      </DialogContent>
    </Dialog>
  );
}

function MarkupForm({ initial, onSaved }: { initial: StoreMarkup; onSaved: () => void }) {
  const save = useSaveStoreMarkup();
  const [kind, setKind] = useState<StoreMarkupKind>(initial.kind);
  const [value, setValue] = useState(String(initial.value));

  const parsed = Number(value);
  const numeric = Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
  const preview = priceWithMarkup(SAMPLE, { kind, value: numeric });

  return (
    <div className="flex flex-col gap-4">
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

        <div className="flex flex-col gap-2">
          <Label htmlFor="store-markup-value">{kind === "percent" ? "Наценка, %" : "Наценка, ₽"}</Label>
          <Input
            id="store-markup-value"
            type="number"
            min={0}
            step={kind === "percent" ? "0.1" : "1"}
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
        </div>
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
                onSuccess: () => {
                  toast.success("Наценка сохранена");
                  onSaved();
                },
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
