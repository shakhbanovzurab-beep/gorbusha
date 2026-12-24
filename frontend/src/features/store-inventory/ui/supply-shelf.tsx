"use client";

import { useState } from "react";

import { useQuery } from "@tanstack/react-query";

import { SegmentedControl } from "@/components/segmented-control";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
import { integer } from "@/features/store-portal/domain/format";
import { useDebouncedValue } from "@/hooks/use-debounced-value";

import { categoriesQuery } from "../model/categories";
import { useSupplyShelf } from "../model/use-supply-shelf";
import { SupplyLeftovers } from "./supply-leftovers";
import { SupplyShelfRow } from "./supply-shelf-row";

type ShelfView = "all" | "unplaced";

const VIEWS: { key: ShelfView; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "unplaced", label: "Без категории" },
];

/** Как товары поставщиков разошлись по категориям магазина: сначала те, кому места не нашлось. */
export function SupplyShelf() {
  const [query, setQuery] = useState("");
  const [view, setView] = useState<ShelfView>("all");
  const applied = useDebouncedValue(query.trim(), 250);
  const shelf = useSupplyShelf({ query: applied, unplaced: view === "unplaced" });
  const categories = useQuery(categoriesQuery);
  const models = shelf.data?.pages.flatMap((page) => page.items) ?? [];
  const first = shelf.data?.pages[0];

  return (
    <>
      <Toolbar>
        <ToolbarSearch value={query} onChange={setQuery} label="Найти товар или категорию" />
        <ToolbarStrip>
          <SegmentedControl label="Какие товары" value={view} onChange={setView} options={VIEWS} />
        </ToolbarStrip>
      </Toolbar>
      <p className="text-muted-foreground text-sm tabular-nums" aria-live="polite">
        {first
          ? `Разложено товаров: ${integer(first.totals.placed)} · без категории: ${integer(first.totals.unplaced)}`
          : "Товары встают в ваши категории сами, новых категорий трансляция не создаёт."}
      </p>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <SupplyLeftovers leftovers={first?.leftovers ?? []} categories={categories.data ?? []} />
        <ShelfState pending={shelf.isPending} failed={shelf.isError} retry={shelf.refetch}>
          {models.length === 0 ? <EmptyShelf view={view} searched={applied !== ""} /> : null}
          <ul className="flex flex-col gap-2">
            {models.map((model) => (
              <SupplyShelfRow key={model.subject} model={model} categories={categories.data ?? []} />
            ))}
          </ul>
        </ShelfState>
        {shelf.hasNextPage ? (
          <div className="flex justify-center py-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => void shelf.fetchNextPage()}
              disabled={shelf.isFetchingNextPage}
            >
              Показать ещё
            </Button>
          </div>
        ) : null}
      </div>
    </>
  );
}

function EmptyShelf({ view, searched }: { view: ShelfView; searched: boolean }) {
  const text = view === "unplaced" && !searched ? "У всех товаров есть категория." : "Ничего не найдено.";
  return <p className="py-12 text-center text-muted-foreground text-sm">{text}</p>;
}

function ShelfState({
  pending,
  failed,
  retry,
  children,
}: {
  pending: boolean;
  failed: boolean;
  retry: () => unknown;
  children: React.ReactNode;
}) {
  if (pending) return <p className="py-12 text-center text-muted-foreground text-sm">Загружаем товары…</p>;
  if (!failed) return children;
  return (
    <div className="flex flex-col items-center gap-3 py-12 text-sm">
      <p>Не удалось загрузить категории товаров</p>
      <Button type="button" variant="outline" onClick={() => void retry()}>
        Повторить
      </Button>
    </div>
  );
}
