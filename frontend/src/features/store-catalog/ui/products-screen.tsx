import { ListLoadFailed, ListLoading } from "@/components/list-load-state";

import { useMarketRows } from "../model/use-market-rows";
import { CatalogTab } from "./catalog-tab";

/** The market: one catalogue page with its markup control in the toolbar. */
export function ProductsScreen() {
  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col">
      <h1 className="sr-only">Каталог</h1>
      <Market />
    </div>
  );
}

function Market() {
  const market = useMarketRows();
  if (market.data) return <CatalogTab rows={market.data} />;
  if (market.isError) return <ListLoadFailed title="Не удалось загрузить каталог" onRetry={market.refetch} />;
  return <ListLoading label="Загружаем каталог…" />;
}
