import { PageMeta } from "@/app/root/page-meta";
import { SuppliersScreen } from "@/features/store-catalog/ui/suppliers-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Поставщики" />
      <SuppliersScreen />
    </>
  );
}
