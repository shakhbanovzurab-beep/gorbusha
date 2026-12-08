import { Sheet, SheetContent } from "@/components/ui/sheet";
import type { CATEGORY_LABELS } from "@/features/products/ui/format";

import type { SupplierProfile } from "../domain/supplier";
import { SupplierActions } from "./supplier-actions";
import { SupplierDetails, SupplierHeader, SupplierProducts } from "./supplier-sheet-sections";

export interface SupplierSheetProduct {
  key: string;
  name: string;
  category: keyof typeof CATEGORY_LABELS;
  price: number;
  stock: number | null;
  sku: string | null;
}

/** The partner card behind a directory card: contacts and the goods they currently offer. */
export function SupplierSheet({
  supplier,
  products,
  onClose,
}: {
  supplier: SupplierProfile | null;
  products: SupplierSheetProduct[];
  onClose: () => void;
}) {
  return (
    <Sheet open={supplier !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-lg">
        {supplier ? (
          <>
            <SupplierHeader supplier={supplier} />
            <div className="flex flex-col gap-6 p-5">
              <SupplierDetails supplier={supplier} />
              <SupplierProducts products={products} />
            </div>
            <SupplierActions supplierId={supplier.id} supplierName={supplier.name} />
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
