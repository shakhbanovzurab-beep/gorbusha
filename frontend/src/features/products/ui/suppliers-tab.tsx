"use client";

import { useEffect, useState } from "react";

import { Plus } from "lucide-react";
import { toast } from "sonner";

import { NameDialog, type NameRequest } from "@/components/name-dialog";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { listSupplierStats, type SupplierStats } from "@/features/prices/api/prices-api";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { ApiError } from "@/lib/api/errors";

import { integer } from "./format";
import { SuppliersList } from "./suppliers-list";

function conflictMessage(error: unknown, fallback: string) {
  if (error instanceof ApiError && error.code === "vendor_exists") return "Поставщик с таким именем уже есть";
  return fallback;
}

/** Suppliers behind the price lists: rename them, add new ones and delete a supplier with its files. */
export function SuppliersTab() {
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
        toast.success("Поставщик удалён");
      })
      .catch(() => toast.error("Не удалось удалить поставщика"));
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-muted-foreground text-sm">
          Поставщики, чьи прайсы собирают каталог. Переименуйте или удалите поставщика вместе с его файлами.
        </p>
        <Button type="button" size="sm" onClick={openCreate}>
          <Plus />
          Добавить поставщика
        </Button>
      </div>

      {rows === null ? (
        <div className="h-40 animate-pulse rounded-xl border bg-muted/30" />
      ) : rows.length === 0 ? (
        <div className="rounded-xl border bg-card p-8 text-center">
          <p className="font-medium">Пока нет поставщиков</p>
          <p className="mt-1 text-muted-foreground text-sm">
            Добавьте поставщика и загрузите его прайс — товары появятся в каталоге.
          </p>
        </div>
      ) : (
        <SuppliersList rows={rows} onRename={openRename} onDelete={setDeleting} />
      )}

      <NameDialog request={request} onClose={() => setRequest(null)} />

      <AlertDialog open={deleting !== null} onOpenChange={(open) => (open ? undefined : setDeleting(null))}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить поставщика?</AlertDialogTitle>
            <AlertDialogDescription>
              «{deleting?.name}» и {integer(deleting?.priceLists ?? 0)} его прайсов исчезнут из каталога вместе с{" "}
              {integer(deleting?.offers ?? 0)} предложениями. Товары, которые остались у других поставщиков, сохранятся.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={confirmDelete}>
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
