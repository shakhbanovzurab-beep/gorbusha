import type { ReactNode } from "react";

import { Factory } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { SupplierProfile } from "../domain/supplier";
import { SupplierCard } from "./supplier-card";

/** The directory's result area: a skeleton, the empty state or the partner cards. */
export function SupplierDirectoryBody({
  loading,
  suppliers,
  visible,
  onOpen,
  onReset,
}: {
  loading: boolean;
  suppliers: SupplierProfile[];
  visible: SupplierProfile[];
  onOpen: (supplier: SupplierProfile) => void;
  onReset: () => void;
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
  } else if (visible.length === 0) {
    content = (
      <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
        <Factory className="size-8 text-muted-foreground" aria-hidden="true" />
        <div>
          <p className="font-medium">{suppliers.length === 0 ? "Поставщиков пока нет" : "Поставщики не найдены"}</p>
          <p className="text-muted-foreground text-sm">
            {suppliers.length === 0
              ? "Как только поставщик загрузит прайс, он появится здесь."
              : "Измените запрос или сбросьте фильтры."}
          </p>
        </div>
        {suppliers.length > 0 ? (
          <Button type="button" variant="outline" onClick={onReset}>
            Сбросить фильтры
          </Button>
        ) : null}
      </div>
    );
  } else {
    content = (
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {visible.map((supplier) => (
          <SupplierCard key={supplier.id} supplier={supplier} onOpen={onOpen} />
        ))}
      </div>
    );
  }
  return content;
}
