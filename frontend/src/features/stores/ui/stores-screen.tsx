"use client";

import { useDeferredValue, useState } from "react";

import { cn } from "cn";
import { Search, Store as StoreIcon } from "lucide-react";

import { LoadError } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/errors";
import { useSearchParams } from "@/lib/navigation";

import type { StoreDirectoryItem } from "../domain/directory";
import { STORE_STATUSES, type StoreStatus } from "../domain/store";
import { useStoreDirectory } from "../model/directory";
import { StoreDirectoryGrid } from "./store-directory-grid";
import { StoreDirectorySheet } from "./store-directory-sheet";

const STATUS_OPTIONS = [{ key: "all" as const, label: "Все" }, ...STORE_STATUSES];

/** Все магазины платформы в доме данных поставщика: поиск, статус и курсорная подгрузка. */
export function StoresScreen() {
  const initialQuery = useSearchParams().get("q") ?? "";
  const [query, setQuery] = useState(initialQuery);
  const [status, setStatus] = useState<"all" | StoreStatus>("all");
  const [selected, setSelected] = useState<StoreDirectoryItem | null>(null);
  const deferred = useDeferredValue(query);
  const directory = useStoreDirectory(deferred, status === "all" ? null : status);
  const filtered = query.trim() !== "" || status !== "all";

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Магазины</h1>
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
        <div className="relative w-full sm:min-w-56 sm:flex-1">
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

        <div className="grid grid-cols-2 gap-0.5 rounded-lg border border-border bg-muted/50 p-0.5 sm:flex sm:flex-wrap dark:border-input">
          {STATUS_OPTIONS.map((option) => (
            <button
              key={option.key}
              type="button"
              aria-pressed={status === option.key}
              onClick={() => setStatus(option.key)}
              className={cn(
                "flex h-8 min-w-0 items-center justify-center rounded-md px-2.5 text-sm transition-colors sm:shrink-0 sm:px-3",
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

      <DirectoryContent directory={directory} filtered={filtered} onOpen={setSelected} />
      <StoreDirectorySheet
        store={selected}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
      />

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
  onOpen,
}: {
  directory: ReturnType<typeof useStoreDirectory>;
  filtered: boolean;
  onOpen: (store: StoreDirectoryItem) => void;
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
  return <StoreDirectoryGrid stores={directory.stores} onOpen={onOpen} />;
}
