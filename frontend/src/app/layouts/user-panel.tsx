import { Outlet } from "react-router";

import { CalendarReminders } from "@/features/calendar/ui/calendar-reminders";
import { PanelLayout } from "@/features/shell/ui/panel-layout";

/** Рамка пользовательской панели: сайдбар, шапка и Leo вокруг каждой страницы /app, кроме почты. */
export function Component() {
  return (
    <PanelLayout panel="dashboard">
      <CalendarReminders />
      <Outlet />
    </PanelLayout>
  );
}
