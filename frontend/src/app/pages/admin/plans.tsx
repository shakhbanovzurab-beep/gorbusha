import { PageMeta } from "@/app/root/page-meta";
import { PlansScreen } from "@/features/admin-plans/ui/plans-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Тарифы и промокоды" />
      <PlansScreen />
    </>
  );
}
