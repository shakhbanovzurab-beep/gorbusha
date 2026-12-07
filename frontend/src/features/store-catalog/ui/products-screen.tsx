import { CatalogTab } from "./catalog-tab";

/** The market: one catalogue page with its markup control in the toolbar. */
export function ProductsScreen() {
  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col pb-16">
      <h1 className="sr-only">Каталог</h1>
      <CatalogTab />
    </div>
  );
}
