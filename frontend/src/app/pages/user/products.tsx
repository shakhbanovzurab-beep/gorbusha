import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { ProductsScreen } from "@/features/products/ui/products-screen";

export function Component() {
  const t = useTranslations("shell");
  return (
    <>
      <PageMeta title={t("nav.products")} />
      <ProductsScreen />
    </>
  );
}
