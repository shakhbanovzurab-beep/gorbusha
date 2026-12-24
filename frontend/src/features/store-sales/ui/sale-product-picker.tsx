"use client";

import { useEffect, useState } from "react";

import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { productKey } from "@/features/store-inventory/domain/product";
import { loadProducts } from "@/features/store-inventory/model/products";
import { integer, money } from "@/features/store-portal/domain/format";
import { liveDomains } from "@/lib/api/query-domains";

import type { AddedProduct } from "../domain/sale-lines";

const SEARCH_DELAY_MS = 250;

/** Поиск по «Моим товарам»; товар без артикула или цены продать нельзя, поэтому его здесь нет. */
export function SaleProductPicker({ onPick }: { onPick: (product: AddedProduct) => void }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [applied, setApplied] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => setApplied(query.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [query]);

  const products = useQuery({
    queryKey: ["store-products", "sale-picker", applied],
    queryFn: () => loadProducts({ query: applied, stock: "all" }),
    enabled: open,
    meta: liveDomains("inventory"),
  });
  const goods = (products.data?.items ?? []).flatMap((product) =>
    product.sku.trim() && product.retailPrice !== null ? [{ ...product, price: product.retailPrice }] : [],
  );
  let empty = "Ничего не найдено";
  if (products.isPending) empty = "Загружаем товары…";
  else if (products.isError) empty = "Не удалось загрузить товары";

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline" size="sm" className="self-start max-sm:w-full">
          <Plus data-icon="inline-start" />
          Добавить товар
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[min(26rem,calc(100vw-2rem))] p-0">
        <Command shouldFilter={false}>
          <CommandInput value={query} onValueChange={setQuery} placeholder="Название или артикул" />
          <CommandList>
            <CommandEmpty>{empty}</CommandEmpty>
            <CommandGroup>
              {goods.map((product) => (
                <CommandItem
                  key={productKey(product)}
                  value={productKey(product)}
                  onSelect={() => {
                    onPick({ sku: product.sku, name: product.name, price: product.price });
                    setOpen(false);
                    setQuery("");
                  }}
                  className="items-start justify-between gap-3"
                >
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span className="font-medium">{product.name}</span>
                    <span className="text-muted-foreground text-xs tabular-nums">
                      {product.sku} · {integer(product.stock)} шт. в наличии
                    </span>
                  </span>
                  <span className="shrink-0 tabular-nums">{money(product.price)}</span>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
