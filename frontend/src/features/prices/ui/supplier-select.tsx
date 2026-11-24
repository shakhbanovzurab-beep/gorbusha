"use client";

import { useTranslations } from "use-intl";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import type { Supplier } from "../domain/contracts";

/** Picks the supplier a price list belongs to; disabled while its import is running. */
export function SupplierSelect({
  suppliers,
  value,
  disabled,
  onChange,
  className,
}: {
  suppliers: Supplier[];
  value: string;
  disabled?: boolean;
  onChange: (supplierId: string) => void;
  className?: string;
}) {
  const t = useTranslations("prices");
  return (
    <Select value={value} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger size="sm" className={className} aria-label={t("table.supplier")}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {suppliers.map((supplier) => (
          <SelectItem key={supplier.id} value={supplier.id}>
            {supplier.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
