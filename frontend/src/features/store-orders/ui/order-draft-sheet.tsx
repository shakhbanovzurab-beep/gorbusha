"use client";

import { type ReactNode, useMemo, useState } from "react";

import { ArrowRight, Plus } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { integer, itemsLabel } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import { type StoreOrder, storeOrderSupplierLabel, storeOrderSupplierNames, storeOrderUnits } from "../domain/order";
import { useStoreOrdersStore } from "../model/store";
import { DraftBulkBar } from "./draft-bulk-bar";
import { DraftGroups } from "./draft-groups";
import { DraftSheetFooter } from "./draft-sheet-footer";
import { StoreOrderStatusBadge } from "./order-badges";

/** The editable draft: add from the market, change quantities and prices, remove lines and send. */
export function OrderDraftSheet({
  order,
  onOpenChange,
}: {
  order: StoreOrder | null;
  onOpenChange: (open: boolean) => void;
}) {
  const updateQuantity = useStoreOrdersStore((state) => state.updateQuantity);
  const setItemsQuantity = useStoreOrdersStore((state) => state.setItemsQuantity);
  const adjustItemsQuantity = useStoreOrdersStore((state) => state.adjustItemsQuantity);
  const removeItems = useStoreOrdersStore((state) => state.removeItems);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const items = useMemo(() => {
    if (!order) return [];
    const term = query.trim().toLocaleLowerCase();
    if (!term) return order.items;
    return order.items.filter((item) =>
      [item.name, item.sku ?? "", item.supplierName ?? order.supplierName].join(" ").toLocaleLowerCase().includes(term),
    );
  }, [order, query]);
  const allSelected = items.length > 0 && items.every((item) => selected.has(item.id));
  const selectedIds = [...selected].filter((id) => order?.items.some((item) => item.id === id));
  const supplierNames = order ? storeOrderSupplierNames(order) : [];

  if (!order) {
    return (
      <Sheet open={false} onOpenChange={onOpenChange}>
        <SheetContent />
      </Sheet>
    );
  }

  const toggle = (itemId: string, checked: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(itemId);
      else next.delete(itemId);
      return next;
    });
  const toggleAll = (checked: boolean) => setSelected(checked ? new Set(items.map((item) => item.id)) : new Set());
  const removeSelected = () => {
    if (selectedIds.length === 0) return;
    void removeItems(order.id, selectedIds)
      .then(() => {
        setSelected(new Set());
        toast.success(`Удалено позиций: ${integer(selectedIds.length)}`);
      })
      .catch((error: unknown) => toast.error("Не удалось удалить позиции", { description: String(error) }));
  };

  let body: ReactNode;
  if (order.items.length === 0) {
    body = (
      <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-12 text-center">
        <p className="font-medium">В заказе пока нет товаров</p>
        <p className="max-w-sm text-muted-foreground text-sm">
          Добавляйте товары из каталога — количество можно менять здесь, цену назначает поставщик.
        </p>
        <Button asChild>
          <Link href="/store/products" onClick={() => onOpenChange(false)}>
            Перейти в каталог
            <ArrowRight className="rtl:-scale-x-100" />
          </Link>
        </Button>
      </div>
    );
  } else if (items.length === 0) {
    body = <p className="px-2 py-10 text-center text-muted-foreground text-sm">По запросу ничего не найдено.</p>;
  } else {
    body = (
      <DraftGroups
        order={order}
        items={items}
        selected={selected}
        onToggle={toggle}
        onQuantity={(itemId, quantity) => {
          void updateQuantity(order.id, itemId, quantity).catch((error: unknown) =>
            toast.error("Не удалось изменить количество", { description: String(error) }),
          );
        }}
        onRemove={(itemId) => {
          void removeItems(order.id, [itemId])
            .then(() =>
              setSelected((current) => {
                const next = new Set(current);
                next.delete(itemId);
                return next;
              }),
            )
            .catch((error: unknown) => toast.error("Не удалось удалить позицию", { description: String(error) }));
        }}
      />
    );
  }

  return (
    <Sheet open={order !== null} onOpenChange={onOpenChange}>
      <SheetContent
        className="flex w-full flex-col gap-0 overflow-hidden p-0"
        style={{ width: "min(92vw, 56rem)", maxWidth: "none" }}
      >
        <SheetHeader className="gap-2 border-b p-5 pe-12">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <SheetTitle>Заказ {order.number}</SheetTitle>
              <SheetDescription className="truncate">{storeOrderSupplierLabel(order)}</SheetDescription>
            </div>
            <StoreOrderStatusBadge status={order.status} />
          </div>
          <p className="text-muted-foreground text-xs">
            {itemsLabel(order.items.length)} · {integer(storeOrderUnits(order))} шт. · изменения сохраняются
            автоматически
          </p>
        </SheetHeader>

        <div className="flex flex-col gap-2 border-b p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Input
              type="search"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setSelected(new Set());
              }}
              placeholder="Поиск по составу заказа"
              aria-label="Поиск по составу заказа"
              className="h-9 min-w-48 flex-1"
            />
            <Button asChild variant="outline" size="sm">
              <Link href="/store/products" onClick={() => onOpenChange(false)}>
                <Plus />
                Добавить товары
              </Link>
            </Button>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={allSelected}
                onCheckedChange={(checked) => toggleAll(checked === true)}
                aria-label="Выбрать все позиции заказа"
              />
              Выбрать все{items.length > 0 ? ` (${integer(items.length)})` : ""}
            </div>
            <span className="text-muted-foreground text-xs">
              {supplierNames.length > 1
                ? `Позиции от ${supplierNames.length} поставщиков`
                : storeOrderSupplierLabel(order)}
            </span>
          </div>
          <DraftBulkBar
            count={selectedIds.length}
            onAdjust={(delta) => {
              void adjustItemsQuantity(order.id, selectedIds, delta).catch((error: unknown) =>
                toast.error("Не удалось изменить количество", { description: String(error) }),
              );
            }}
            onSet={(quantity) => {
              void setItemsQuantity(order.id, selectedIds, quantity).catch((error: unknown) =>
                toast.error("Не удалось изменить количество", { description: String(error) }),
              );
            }}
            onRemove={removeSelected}
            onClear={() => setSelected(new Set())}
          />
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-4">{body}</div>

        <DraftSheetFooter order={order} supplierNames={supplierNames} onClose={() => onOpenChange(false)} />
      </SheetContent>
    </Sheet>
  );
}
