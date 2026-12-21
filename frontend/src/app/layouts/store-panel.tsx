import { useEffect } from "react";

import { Outlet } from "react-router";

import { PanelLayout } from "@/features/shell/ui/panel-layout";
import { prefetchMarket } from "@/features/store-catalog/model/market-api";
import { useStoreOrdersLive } from "@/features/store-orders/model/use-orders-live";

/** Рамка панели магазина: сайдбар, шапка и Leo вокруг каждой страницы /store. */
export function Component() {
  // Статус заказа, изменённый поставщиком, приходит сразу на любой странице панели.
  useStoreOrdersLive();
  // Каталог открывается с уже загруженной витриной: она грузится фоном при входе в панель.
  useEffect(() => {
    prefetchMarket();
  }, []);
  return (
    <PanelLayout panel="store">
      <Outlet />
    </PanelLayout>
  );
}
