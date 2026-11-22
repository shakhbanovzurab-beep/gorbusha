import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { OrdersScreen } from "@/features/commerce/ui/orders-screen";

export function Component() {
  const t = useTranslations("shell");
  return (
    <>
      <PageMeta title={t("nav.orders")} />
      <OrdersScreen />
    </>
  );
}
