import { PageMeta } from "@/app/root/page-meta";
import { ProductsScreen } from "@/features/store-inventory/ui/products-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Мои товары" />
      <ProductsScreen />
    </>
  );
}
