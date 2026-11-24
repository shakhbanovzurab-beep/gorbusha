"use client";

import { useEffect, useState } from "react";

import { cn } from "cn";
import { Building2, Plus } from "lucide-react";
import { toast } from "sonner";

import { NameDialog, type NameRequest } from "@/components/name-dialog";
import { Button } from "@/components/ui/button";
import { listSupplierStats, type SupplierStats } from "@/features/prices/api/prices-api";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { ApiError } from "@/lib/api/errors";

import { integer } from "./format";
import { SupplierDeleteDialog, SupplierMenu } from "./supplier-row-menu";

function conflictMessage(error: unknown, fallback: string) {
  if (error instanceof ApiError && error.code === "vendor_exists") return "Поставщик с таким именем уже есть";
  return fallback;
}

/** The suppliers beside their price lists: choose one to filter the table, or manage the list. */
export function SuppliersPanel({
  selected,
  onSelect,
  onDeleted,
}: {
  selected: string | null;
  onSelect: (id: string | null) => void;
  onDeleted: (id: string) => void;
}) {
  const addSupplier = usePricesStore((state) => state.addSupplier);
  const renameSupplier = usePricesStore((state) => state.renameSupplier);
  const removeSupplier = usePricesStore((state) => state.removeSupplier);
  const [rows, setRows] = useState<SupplierStats[] | null>(null);
  const [request, setRequest] = useState<NameRequest | null>(null);
  const [deleting, setDeleting] = useState<SupplierStats | null>(null);

  useEffect(() => {
    let alive = true;
    listSupplierStats()
      .then((found) => {
        if (alive) setRows(found);
      })
      .catch(() => {
        if (alive) {
          setRows([]);
          toast.error("Не удалось загрузить поставщиков");
        }
      });
    return () => {
      alive = false;
    };
  }, []);

  const openCreate = () =>
    setRequest({
      title: "Новый поставщик",
      initial: "",
      submitLabel: "Добавить",
      onSubmit: (name) => {
        void addSupplier(name)
          .then((created) => {
            setRows((current) =>
              [...(current ?? []), { ...created, priceLists: 0, offers: 0, lastUploadedAt: null }].sort((left, right) =>
                left.name.localeCompare(right.name, "ru"),
              ),
            );
            toast.success("Поставщик добавлен");
          })
          .catch((error) => toast.error(conflictMessage(error, "Не удалось добавить поставщика")));
      },
    });

  const openRename = (row: SupplierStats) =>
    setRequest({
      title: "Переименовать поставщика",
      initial: row.name,
      submitLabel: "Сохранить",
      onSubmit: (name) => {
        void renameSupplier(row.id, name)
          .then(() => {
            setRows((current) =>
              (current ?? [])
                .map((item) => (item.id === row.id ? { ...item, name } : item))
                .sort((left, right) => left.name.localeCompare(right.name, "ru")),
            );
            toast.success("Поставщик переименован");
          })
          .catch((error) => toast.error(conflictMessage(error, "Не удалось переименовать поставщика")));
      },
    });

  const confirmDelete = () => {
    const target = deleting;
    setDeleting(null);
    if (!target) return;
    void removeSupplier(target.id)
      .then(() => {
        setRows((current) => (current ?? []).filter((item) => item.id !== target.id));
        onDeleted(target.id);
        toast.success("Поставщик удалён");
      })
      .catch(() => toast.error("Не удалось удалить поставщика"));
  };

  return (
    <div className="flex flex-col gap-2 rounded-xl border bg-card p-3 xl:sticky xl:top-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-medium text-sm">Поставщики</h2>
        <Button type="button" size="sm" variant="outline" onClick={openCreate}>
          <Plus />
          Добавить
        </Button>
      </div>

      {rows === null ? (
        <div className="flex flex-col gap-1">
          {[0, 1, 2].map((key) => (
            <div key={key} className="h-13 animate-pulse rounded-lg bg-muted/40" />
          ))}
        </div>
      ) : (
        <div className="flex max-h-[26rem] flex-col gap-0.5 overflow-y-auto">
          <button
            type="button"
            onClick={() => onSelect(null)}
            className={cn(
              "flex items-center justify-between gap-2 rounded-lg px-2 py-2 text-start text-sm transition-colors hover:bg-muted/60",
              selected === null && "bg-muted",
            )}
          >
            <span className="font-medium">Все поставщики</span>
            <span className="text-muted-foreground text-xs tabular-nums">{rows.length}</span>
          </button>
          {rows.map((row) => (
            <div
              key={row.id}
              className={cn(
                "group flex items-start gap-1 rounded-lg pr-1 transition-colors hover:bg-muted/60",
                selected === row.id && "bg-muted",
              )}
            >
              <button
                type="button"
                onClick={() => onSelect(selected === row.id ? null : row.id)}
                className="flex min-w-0 flex-1 items-start gap-2 px-2 py-2 text-start"
              >
                <Building2 className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                <span className="flex min-w-0 flex-col gap-0.5">
                  <span className="truncate font-medium text-sm" dir="auto">
                    {row.name}
                  </span>
                  <span className="text-muted-foreground text-xs">
                    {integer(row.priceLists)} прайсов · {integer(row.offers)} предложений
                  </span>
                </span>
              </button>
              <SupplierMenu row={row} onRename={openRename} onDelete={setDeleting} />
            </div>
          ))}
          {rows.length === 0 ? (
            <p className="px-2 py-4 text-center text-muted-foreground text-sm">
              Поставщиков пока нет. Добавьте первого — и загрузите его прайс.
            </p>
          ) : null}
        </div>
      )}

      <NameDialog request={request} onClose={() => setRequest(null)} />

      <SupplierDeleteDialog target={deleting} onClose={() => setDeleting(null)} onConfirm={confirmDelete} />
    </div>
  );
}
