import { PageMeta } from "@/app/root/page-meta";
import { OrdersScreen } from "@/features/store-orders/ui/orders-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Закупки" />
      <OrdersScreen />
    </>
  );
}
