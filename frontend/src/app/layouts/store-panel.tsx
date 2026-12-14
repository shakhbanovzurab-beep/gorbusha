import { useEffect } from "react";

import { Outlet } from "react-router";

import { PanelLayout } from "@/features/shell/ui/panel-layout";
import { prefetchMarket } from "@/features/store-catalog/model/market-api";

/** Рамка панели магазина: сайдбар, шапка и Leo вокруг каждой страницы /store. */
export function Component() {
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
