"use client";

import { useState } from "react";

import { SegmentedControl } from "@/components/segmented-control";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { integer } from "@/features/store-portal/domain/format";
import { useDebouncedValue } from "@/hooks/use-debounced-value";

import { SUPPLY_VIEWS, type SupplyOverview, type SupplyView } from "../domain/supply";
import { useSupplyDecision, useSupplyGoods } from "../model/use-supply";
import { SupplyGoodCard } from "./supply-good-card";

const EVERYONE = "all";

/** Товары поставщиков: что показывать, у кого брать и с какой наценкой; решение — по одному или всем найденным. */
export function SupplyGoods({ overview }: { overview: SupplyOverview }) {
  const [query, setQuery] = useState("");
  const [view, setView] = useState<SupplyView>("all");
  const [supplier, setSupplier] = useState(EVERYONE);
  const applied = useDebouncedValue(query.trim(), 250);
  const supplierId = supplier === EVERYONE ? "" : supplier;
  const goods = useSupplyGoods({ query: applied, view, supplierId });
  const decision = useSupplyDecision();
  const items = goods.data?.pages.flatMap((page) => page.items) ?? [];
  const total = goods.data?.pages[0]?.total ?? 0;
  const matching = { q: applied, view, category: "", ...(supplierId ? { supplier_id: supplierId } : {}) };
  // Пока ввод не применён, «все найденные» значили бы не то, что на экране.
  const settled = applied === query.trim() && goods.isSuccess && !goods.isFetching;
  const busy = decision.isPending || !settled || total === 0;

  return (
    <>
      <Toolbar>
        <ToolbarSearch value={query} onChange={setQuery} label="Найти товар поставщиков" />
        <ToolbarStrip>
          <Select value={supplier} onValueChange={setSupplier}>
            <SelectTrigger className="w-44" aria-label="Поставщик">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={EVERYONE}>Все поставщики</SelectItem>
              {overview.suppliers.map((item) => (
                <SelectItem key={item.id} value={item.id}>
                  {item.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <SegmentedControl label="Какие товары" value={view} onChange={setView} options={SUPPLY_VIEWS} />
        </ToolbarStrip>
      </Toolbar>

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <p className="me-auto text-muted-foreground tabular-nums" aria-live="polite">
          Найдено: {integer(total)}
        </p>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => decision.mutate({ matching, included: true })}
        >
          Показать все найденные
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => decision.mutate({ matching, included: false })}
        >
          Убрать все найденные
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <GoodsState pending={goods.isPending} failed={goods.isError} empty={items.length === 0} retry={goods.refetch} />
        <ul className="flex flex-col gap-2">
          {items.map((good) => (
            <SupplyGoodCard key={good.sku} good={good} />
          ))}
        </ul>
        {goods.hasNextPage ? (
          <div className="flex justify-center py-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => void goods.fetchNextPage()}
              disabled={goods.isFetchingNextPage}
            >
              Показать ещё
            </Button>
          </div>
        ) : null}
      </div>
    </>
  );
}

function GoodsState({
  pending,
  failed,
  empty,
  retry,
}: {
  pending: boolean;
  failed: boolean;
  empty: boolean;
  retry: () => unknown;
}) {
  if (pending) return <p className="py-12 text-center text-muted-foreground text-sm">Загружаем товары…</p>;
  if (failed) {
    return (
      <div className="flex flex-col items-center gap-3 py-12 text-sm">
        <p>Не удалось загрузить товары поставщиков</p>
        <Button type="button" variant="outline" onClick={() => void retry()}>
          Повторить
        </Button>
      </div>
    );
  }
  return empty ? <p className="py-12 text-center text-muted-foreground text-sm">Ничего не найдено.</p> : null;
}
