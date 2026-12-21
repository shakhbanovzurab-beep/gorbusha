"use client";

import { useEffect, useState } from "react";

import { toast } from "sonner";

import { isPriceFile } from "@/features/prices/domain/contracts";

import { importFailure } from "../domain/import-job";
import {
  createPriceListFile,
  loadPriceLists,
  openPriceList,
  removePriceList,
  replacePriceListFile,
  type StorePriceList,
  type StorePriceListDetail,
  waitPriceList,
} from "./price-import";

/** The state and actions of the store's price lists inside the import dialog. */
export function usePriceLists(open: boolean, onImported: () => void) {
  const [lists, setLists] = useState<StorePriceList[]>([]);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [opening, setOpening] = useState<StorePriceListDetail | null>(null);
  const [deleting, setDeleting] = useState<StorePriceList | null>(null);
  const [bulkDeleting, setBulkDeleting] = useState(false);

  useEffect(() => {
    if (!open) return;
    let active = true;
    void loadPriceLists()
      .then((rows) => {
        if (active) setLists(rows);
      })
      .catch((error: unknown) => {
        if (active) toast.error("Не удалось загрузить прайсы", { description: String(error) });
      });
    return () => {
      active = false;
    };
  }, [open]);

  const refresh = async () => {
    try {
      setLists(await loadPriceLists());
    } catch (error) {
      toast.error("Не удалось обновить список прайсов", { description: String(error) });
    }
  };

  const toggle = (id: string, on: boolean) => {
    setSelected((current) => {
      const next = new Set(current);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  };

  const toggleAll = (on: boolean) => {
    setSelected(on ? new Set(lists.map((item) => item.id)) : new Set());
  };

  const importFiles = async (incoming: File[], target?: StorePriceList) => {
    const accepted = incoming.filter((file) => isPriceFile(file.name));
    if (accepted.length < incoming.length) {
      toast.error("Этот формат не поддерживается: загрузите таблицу, CSV, PDF или документ");
    }
    if (accepted.length === 0 || busy) return;
    setBusy(true);
    const outcomes = await Promise.allSettled(
      accepted.map(async (file) => {
        const started = target ? await replacePriceListFile(target.id, file) : await createPriceListFile(file);
        setLists((current) =>
          target ? current.map((item) => (item.id === started.id ? started : item)) : [started, ...current],
        );
        const finished = await waitPriceList(started.id);
        setLists((current) => current.map((item) => (item.id === finished.id ? finished : item)));
        return finished;
      }),
    ).finally(() => setBusy(false));
    await refresh();
    onImported();
    const failed = outcomes.find((result) => result.status === "rejected" || result.value.status === "failed");
    if (failed) {
      const description = failureOf(failed);
      toast.error(target ? "Не удалось заменить прайс" : "Часть прайсов не загружена", { description });
    } else if (target) {
      toast.success("Файл заменён");
    } else if (accepted.length > 1) {
      toast.success(`Прайсы загружены: ${accepted.length}`);
    } else {
      toast.success("Прайс загружен");
    }
  };

  const removeOne = (id: string) => {
    void removePriceList(id).then(
      async () => {
        setDeleting(null);
        await refresh();
        onImported();
        toast.success("Прайс удалён");
      },
      (error: unknown) => toast.error("Не удалось удалить прайс", { description: String(error) }),
    );
  };

  const removeSelected = () => {
    const ids = lists.filter((item) => selected.has(item.id)).map((item) => item.id);
    setBulkDeleting(false);
    if (ids.length === 0) return;
    setBusy(true);
    void Promise.allSettled(ids.map((id) => removePriceList(id)))
      .then(async (results) => {
        const failed = results.filter((result) => result.status === "rejected").length;
        setSelected(new Set());
        await refresh();
        onImported();
        if (failed > 0) toast.error("Часть прайсов не удалена", { description: `Ошибок: ${failed}` });
        else toast.success("Прайсы удалены");
      })
      .finally(() => setBusy(false));
  };

  const openDetail = (id: string) => {
    void openPriceList(id).then(setOpening, (error: unknown) =>
      toast.error("Не удалось открыть прайс", { description: String(error) }),
    );
  };

  return {
    lists,
    selected,
    busy,
    opening,
    setOpening,
    deleting,
    setDeleting,
    bulkDeleting,
    setBulkDeleting,
    toggle,
    toggleAll,
    importFiles,
    removeOne,
    removeSelected,
    openDetail,
  };
}

function failureOf(result: PromiseSettledResult<StorePriceList>): string {
  if (result.status === "fulfilled") return importFailure(result.value.errorCode);
  return result.reason instanceof Error ? result.reason.message : String(result.reason);
}
