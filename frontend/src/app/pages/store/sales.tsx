import { PageMeta } from "@/app/root/page-meta";
import { SalesScreen } from "@/features/store-sales/ui/sales-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Продажи" />
      <SalesScreen />
    </>
  );
}
