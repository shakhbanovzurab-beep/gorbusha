import { Outlet } from "react-router";

import { PanelLayout } from "@/features/shell/ui/panel-layout";

/** Рамка панели магазина: сайдбар, шапка и Leo вокруг каждой страницы /store. */
export function Component() {
  return (
    <PanelLayout panel="store">
      <Outlet />
    </PanelLayout>
  );
}
