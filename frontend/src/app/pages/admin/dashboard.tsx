import { PageMeta } from "@/app/root/page-meta";
import { DashboardScreen } from "@/features/admin-dashboard/ui/dashboard-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Дашборд" />
      <DashboardScreen />
    </>
  );
}
