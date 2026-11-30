import { PageMeta } from "@/app/root/page-meta";
import { ProductsScreen } from "@/features/store-catalog/ui/products-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Каталог" />
      <ProductsScreen />
    </>
  );
}
