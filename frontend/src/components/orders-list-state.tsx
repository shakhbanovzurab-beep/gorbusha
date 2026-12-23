import { PackageSearch } from "lucide-react";

import { Button } from "@/components/ui/button";

import { ListLoadFailed, ListLoading } from "./list-load-state";

/** What the list's request says about itself: the shape both order screens get from their query. */
export interface OrdersListQuery {
  readonly isPending: boolean;
  readonly isError: boolean;
  readonly hasNextPage: boolean;
  readonly isFetchingNextPage: boolean;
  readonly refetch: () => unknown;
  readonly fetchNextPage: () => unknown;
}

/** The list without rows: still loading, not loaded, or nothing under these filters. */
export function OrdersListEmpty({ query, onReset }: { query: OrdersListQuery; onReset: () => void }) {
  if (query.isPending) return <ListLoading label="Загружаем заказы…" />;
  if (query.isError) return <ListLoadFailed title="Не удалось загрузить заказы" onRetry={query.refetch} />;
  return (
    <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
      <PackageSearch className="size-8 text-muted-foreground" aria-hidden="true" />
      <div>
        <p className="font-medium">Заказов не найдено</p>
        <p className="text-muted-foreground text-sm">Измените запрос или сбросьте фильтры.</p>
      </div>
      <Button type="button" variant="outline" onClick={onReset}>
        Сбросить фильтры
      </Button>
    </div>
  );
}

/** The step to older orders; hidden on the last page. */
export function OrdersListMore({ query }: { query: OrdersListQuery }) {
  if (!query.hasNextPage) return null;
  return (
    <div className="flex justify-center">
      <Button
        type="button"
        variant="outline"
        disabled={query.isFetchingNextPage}
        onClick={() => void query.fetchNextPage()}
      >
        {query.isFetchingNextPage ? "Загружаем…" : "Показать ещё"}
      </Button>
    </div>
  );
}
