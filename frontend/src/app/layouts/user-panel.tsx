import { useEffect } from "react";

import { Outlet } from "react-router";

import { CalendarReminders } from "@/features/calendar/ui/calendar-reminders";
import { useOrdersLive } from "@/features/commerce/model/use-orders-live";
import { useCatalogStore } from "@/features/products/model/catalog-store";
import { PanelLayout } from "@/features/shell/ui/panel-layout";

/** Рамка пользовательской панели: сайдбар, шапка и Leo вокруг каждой страницы /app, кроме почты. */
export function Component() {
  // Новый заказ от магазина появляется сразу на любой странице: в списке, счётчике сайдбара и сводке.
  useOrdersLive();
  // «Товары» открываются с уже загруженным каталогом: он грузится фоном при входе в панель.
  useEffect(() => {
    void useCatalogStore
      .getState()
      .load()
      .catch(() => undefined);
  }, []);
  return (
    <PanelLayout panel="dashboard">
      <CalendarReminders />
      <Outlet />
    </PanelLayout>
  );
}
