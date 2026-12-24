"use client";

import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import type { SupplyOverview } from "../domain/supply";
import { SupplyGoods } from "./supply-goods";
import { SupplyShelf } from "./supply-shelf";
import { SupplySuppliers } from "./supply-suppliers";

/** Настройка трансляции: какие товары, чьи и по какой цене попадают в витрину магазина. */
export function SupplyDialog({
  open,
  onOpenChange,
  overview,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  overview: SupplyOverview;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex h-[90dvh] flex-col overflow-hidden sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            Трансляция ассортимента
            <Badge variant="secondary">Beta</Badge>
          </DialogTitle>
          <DialogDescription>
            Одинаковый товар разных поставщиков — модель, память, цвет и страна совпадают — стоит в витрине одной
            позицией. Цены и остатки обновляются сами.
          </DialogDescription>
        </DialogHeader>
        <Tabs defaultValue="goods" className="min-h-0 flex-1">
          <TabsList>
            <TabsTrigger value="goods">Товары</TabsTrigger>
            <TabsTrigger value="categories">Категории</TabsTrigger>
            <TabsTrigger value="suppliers">Что транслировать</TabsTrigger>
          </TabsList>
          <TabsContent value="goods" className="flex min-h-0 flex-col gap-3">
            <SupplyGoods overview={overview} />
          </TabsContent>
          <TabsContent value="categories" className="flex min-h-0 flex-col gap-3">
            <SupplyShelf />
          </TabsContent>
          <TabsContent value="suppliers" className="min-h-0 overflow-y-auto">
            <SupplySuppliers overview={overview} />
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
