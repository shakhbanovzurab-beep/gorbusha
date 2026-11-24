"use client";

import { useEffect, useState } from "react";

import { cn } from "cn";
import { Plus, Upload } from "lucide-react";
import { toast } from "sonner";

import { NameDialog, type NameRequest } from "@/components/name-dialog";
import { Button } from "@/components/ui/button";
import { listSupplierStats, type SupplierStats } from "@/features/prices/api/prices-api";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { ApiError } from "@/lib/api/errors";

import { SupplierDeleteDialog, SupplierMenu } from "./supplier-row-menu";

function conflictMessage(error: unknown, fallback: string) {
  if (error instanceof ApiError && error.code === "vendor_exists") return "Поставщик с таким именем уже есть";
  return fallback;
}

/** Supplier chips filter the price table; the menu on a chip renames or deletes the supplier. */
export function SupplierFilterBar({
  selected,
  onSelect,
  onDeleted,
  onUpload,
}: {
  selected: string | null;
  onSelect: (id: string | null) => void;
  onDeleted: (id: string) => void;
  onUpload: () => void;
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
            onSelect(created.id);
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
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => onSelect(null)}
          className={cn(
            "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-sm transition-colors",
            selected === null ? "border-transparent bg-foreground text-background" : "bg-background hover:bg-muted/60",
          )}
        >
          Все поставщики
        </button>

        {rows === null
          ? [0, 1, 2].map((key) => <div key={key} className="h-8 w-32 animate-pulse rounded-full bg-muted/50" />)
          : rows.map((row) => {
              const active = selected === row.id;
              return (
                <div
                  key={row.id}
                  className={cn(
                    "group inline-flex h-8 items-center rounded-full border transition-colors",
                    active ? "border-transparent bg-foreground text-background" : "bg-background hover:bg-muted/60",
                  )}
                >
                  <button
                    type="button"
                    onClick={() => onSelect(active ? null : row.id)}
                    title={`${row.priceLists} прайсов · ${row.offers} предложений`}
                    className="flex h-full max-w-56 items-center rounded-full ps-3 pe-1 text-sm"
                  >
                    <span className="truncate">{row.name}</span>
                  </button>
                  <SupplierMenu
                    row={row}
                    onRename={openRename}
                    onDelete={setDeleting}
                    triggerClassName={cn(
                      "me-0.5 shrink-0 hover:bg-current/10",
                      active ? "text-background/70 hover:text-background" : "text-muted-foreground",
                    )}
                  />
                </div>
              );
            })}

        <button
          type="button"
          onClick={openCreate}
          className="inline-flex h-8 items-center gap-1.5 rounded-full border border-dashed px-3 text-muted-foreground text-sm transition-colors hover:bg-muted/60 hover:text-foreground"
        >
          <Plus className="size-3.5" />
          Поставщик
        </button>
      </div>

      <Button type="button" size="sm" onClick={onUpload}>
        <Upload />
        Загрузить прайс
      </Button>

      <NameDialog request={request} onClose={() => setRequest(null)} />
      <SupplierDeleteDialog target={deleting} onClose={() => setDeleting(null)} onConfirm={confirmDelete} />
    </div>
  );
}
