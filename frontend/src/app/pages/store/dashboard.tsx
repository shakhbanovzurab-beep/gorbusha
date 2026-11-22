import { PageMeta } from "@/app/root/page-meta";
import { DashboardScreen } from "@/features/store-dashboard/ui/dashboard-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Дашборд магазина" />
      <DashboardScreen />
    </>
  );
}
