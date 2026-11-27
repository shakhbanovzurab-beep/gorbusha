"use client";

import { useDeferredValue, useState } from "react";

import { cn } from "cn";
import { Search, Store as StoreIcon } from "lucide-react";

import { LoadError } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { errorMessage } from "@/lib/errors";

import type { StoreDirectoryItem } from "../domain/directory";
import { STORE_STATUSES, type StoreStatus } from "../domain/store";
import { useStoreDirectory } from "../model/directory";
import { date, initials } from "./format";
import { StoreStatusBadge } from "./status-badge";

const STATUS_OPTIONS = [{ key: "all" as const, label: "Все" }, ...STORE_STATUSES];

/** Все магазины платформы в доме данных поставщика: поиск, статус и курсорная подгрузка. */
export function StoresScreen() {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"all" | StoreStatus>("all");
  const deferred = useDeferredValue(query);
  const directory = useStoreDirectory(deferred, status === "all" ? null : status);
  const filtered = query.trim() !== "" || status !== "all";

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <div className="flex flex-col gap-1">
        <h1 className="font-semibold text-2xl tracking-tight">Магазины</h1>
        <p className="text-muted-foreground text-sm">Все магазины платформы, зарегистрированные в вашем доме данных.</p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search
            className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Поиск по магазину, городу или телефону"
            aria-label="Поиск по магазину, городу или телефону"
            className="ps-8"
          />
        </div>

        <div className="flex h-8 max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
          {STATUS_OPTIONS.map((option) => (
            <button
              key={option.key}
              type="button"
              aria-pressed={status === option.key}
              onClick={() => setStatus(option.key)}
              className={cn(
                "flex h-full shrink-0 items-center rounded-md px-3 text-sm transition-colors",
                status === option.key
                  ? "bg-background font-medium text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <DirectoryContent directory={directory} filtered={filtered} />

      {directory.hasNextPage ? (
        <Button
          variant="outline"
          onClick={() => void directory.fetchNextPage()}
          disabled={directory.isFetchingNextPage}
          className="self-center"
        >
          {directory.isFetchingNextPage ? "Загружается…" : "Показать ещё"}
        </Button>
      ) : null}
    </div>
  );
}

function DirectoryContent({
  directory,
  filtered,
}: {
  directory: ReturnType<typeof useStoreDirectory>;
  filtered: boolean;
}) {
  if (directory.isError) {
    return (
      <LoadError
        title="Не удалось загрузить магазины"
        message={errorMessage(directory.error) ?? "Сервер не ответил. Попробуйте ещё раз."}
        onRetry={() => void directory.refetch()}
      />
    );
  }
  if (directory.isPending) {
    return (
      <div className="flex flex-col gap-2" aria-busy="true">
        <span className="sr-only" role="status">
          Загрузка магазинов…
        </span>
        <Skeleton className="h-12" />
        <Skeleton className="h-12" />
        <Skeleton className="h-12" />
      </div>
    );
  }
  if (directory.stores.length === 0) {
    return (
      <Empty className="rounded-xl border bg-card py-16">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <StoreIcon aria-hidden="true" />
          </EmptyMedia>
          <EmptyTitle>{filtered ? "Ничего не найдено" : "Магазинов пока нет"}</EmptyTitle>
          <EmptyDescription>
            {filtered
              ? "Измените запрос или сбросьте фильтр по статусу."
              : "Здесь появятся магазины, зарегистрированные на платформе."}
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  }
  return <StoresTable stores={directory.stores} />;
}

function StoresTable({ stores }: { stores: StoreDirectoryItem[] }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table className="min-w-[760px]">
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="px-4 text-start">Магазин</TableHead>
            <TableHead className="px-3 text-start">Город</TableHead>
            <TableHead className="px-3 text-start">Телефон</TableHead>
            <TableHead className="px-3 text-start">Статус</TableHead>
            <TableHead className="px-3 text-start">Регистрация</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {stores.map((store) => (
            <TableRow key={store.id}>
              <TableCell className="px-4 py-2.5">
                <div className="flex items-center gap-3">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted font-medium text-muted-foreground text-xs">
                    {initials(store.name)}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-medium">{store.name}</p>
                    <p className="truncate text-muted-foreground text-xs">{store.profile || "Профиль не заполнен"}</p>
                  </div>
                </div>
              </TableCell>
              <TableCell className="px-3 py-2.5">{store.city || "—"}</TableCell>
              <TableCell className="px-3 py-2.5 tabular-nums">
                {store.phone ? (
                  <a href={`tel:${store.phone.replace(/[^\d+]/g, "")}`} className="hover:underline">
                    {store.phone}
                  </a>
                ) : (
                  "—"
                )}
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <StoreStatusBadge status={store.status} />
              </TableCell>
              <TableCell className="px-3 py-2.5 text-muted-foreground">
                {store.registered_at ? date(store.registered_at) : "—"}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
