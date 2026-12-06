import type { ReactNode } from "react";

import { Factory } from "lucide-react";

import type { SupplierProfile } from "../domain/supplier";
import { SupplierCard } from "./supplier-card";

/** The directory's result area: a skeleton, the empty state or the partner cards. */
export function SupplierDirectoryBody({
  loading,
  suppliers,
  onOpen,
}: {
  loading: boolean;
  suppliers: SupplierProfile[];
  onOpen: (supplier: SupplierProfile) => void;
}) {
  let content: ReactNode;
  if (loading && suppliers.length === 0) {
    content = (
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[0, 1, 2].map((key) => (
          <div key={key} className="h-72 animate-pulse rounded-xl border bg-muted/30" />
        ))}
      </div>
    );
  } else if (suppliers.length === 0) {
    content = (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <Factory className="size-8 text-muted-foreground" aria-hidden="true" />
        <div>
          <p className="font-medium">Поставщиков пока нет</p>
          <p className="text-muted-foreground text-sm">Как только поставщик загрузит прайс, он появится здесь.</p>
        </div>
      </div>
    );
  } else {
    content = (
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {suppliers.map((supplier) => (
          <SupplierCard key={supplier.id} supplier={supplier} onOpen={onOpen} />
        ))}
      </div>
    );
  }
  return content;
}
