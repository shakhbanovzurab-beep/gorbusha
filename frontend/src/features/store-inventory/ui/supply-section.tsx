"use client";

import { lazy, Suspense, useState } from "react";

import { RadioTower, SlidersHorizontal } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { integer } from "@/features/store-portal/domain/format";

import type { SupplyOverview } from "../domain/supply";
import { SupplyNeeds } from "./supply-needs";

const SupplyDialog = lazy(() => import("./supply-dialog").then((module) => ({ default: module.SupplyDialog })));

/** Трансляция над «Моими товарами»: её размер, настройка и закупка по заказам покупателей. */
export function SupplySection({ overview }: { overview: SupplyOverview }) {
  // Окно остаётся смонтированным после первого открытия, чтобы закрываться с анимацией.
  const [opened, setOpened] = useState(false);
  const [open, setOpen] = useState(false);
  const active = overview.suppliers.filter((supplier) => supplier.enabled).length;

  return (
    <section aria-label="Трансляция ассортимента" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border bg-card px-4 py-3">
        <RadioTower className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
        <div className="min-w-0 flex-1 basis-56">
          <p className="flex flex-wrap items-center gap-2 font-medium text-sm">
            Трансляция ассортимента
            <Badge variant="secondary">Beta</Badge>
          </p>
          <p className="text-muted-foreground text-xs tabular-nums">
            В витрине {integer(overview.broadcast)} из {integer(overview.goods)} товаров · поставщики: {active} из{" "}
            {overview.suppliers.length} · пересечений: {integer(overview.overlaps)}
          </p>
          {overview.unpriced > 0 ? (
            <p className="text-destructive text-xs tabular-nums">
              Без цены: {integer(overview.unpriced)}. Задайте общую наценку магазина, чтобы продавать эти товары.
            </p>
          ) : null}
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => {
            setOpened(true);
            setOpen(true);
          }}
        >
          <SlidersHorizontal />
          Настроить
        </Button>
      </div>

      <SupplyNeeds />

      {opened ? (
        <Suspense fallback={null}>
          <SupplyDialog open={open} onOpenChange={setOpen} overview={overview} />
        </Suspense>
      ) : null}
    </section>
  );
}
