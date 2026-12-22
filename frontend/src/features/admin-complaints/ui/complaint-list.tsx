"use client";

import { cn } from "cn";
import { Flag, Search } from "lucide-react";

import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

import type { ComplaintFilter, ComplaintPage, ComplaintRow, TargetFilter } from "../domain/complaint";
import { reasonLabel, STATUS_FILTERS, STATUS_LABELS, TARGETS } from "../domain/labels";
import { ComplaintStatusBadge } from "./status-badge";

const dateFormatter = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });
const date = (value: string) => dateFormatter.format(new Date(value));

export function ComplaintList({
  page,
  loading,
  selected,
  status,
  target,
  query,
  onStatus,
  onTarget,
  onQuery,
  onSelect,
  className,
}: {
  page: ComplaintPage | undefined;
  loading: boolean;
  selected: string | null;
  status: ComplaintFilter;
  target: TargetFilter;
  query: string;
  onStatus: (value: ComplaintFilter) => void;
  onTarget: (value: TargetFilter) => void;
  onQuery: (value: string) => void;
  onSelect: (id: string) => void;
  className?: string;
}) {
  return (
    <section className={cn("flex min-h-0 flex-col border-r", className)}>
      <header className="flex flex-col gap-3 border-b p-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="font-semibold">Жалобы</h2>
          <span className="rounded-md bg-muted px-1.5 py-0.5 text-muted-foreground text-xs tabular-nums">
            {page?.counts.new ?? 0} новых
          </span>
        </div>
        <ToggleGroup
          type="single"
          size="sm"
          spacing={1}
          value={status}
          onValueChange={(value) => {
            if (value) onStatus(value as ComplaintFilter);
          }}
          className="no-scrollbar -mx-3 w-auto max-w-none justify-start overflow-x-auto overscroll-x-contain px-3 *:shrink-0"
          aria-label="Статус жалобы"
        >
          {STATUS_FILTERS.map((value) => (
            <ToggleGroupItem
              key={value}
              value={value}
              className="data-[state=on]:bg-muted data-[state=on]:text-foreground"
            >
              {STATUS_LABELS[value]}
              {page ? <span className="text-muted-foreground tabular-nums">{page.counts[value] ?? 0}</span> : null}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <div className="flex gap-2">
          <NativeSelect
            className="w-36"
            value={target}
            onChange={(event) => onTarget(event.target.value as TargetFilter)}
            aria-label="Тип объекта"
          >
            <NativeSelectOption value="all">Все объекты</NativeSelectOption>
            <NativeSelectOption value="supplier">{TARGETS.supplier}</NativeSelectOption>
            <NativeSelectOption value="store">{TARGETS.store}</NativeSelectOption>
          </NativeSelect>
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              className="ps-8"
              value={query}
              onChange={(event) => onQuery(event.target.value)}
              placeholder="Имя или ID"
              aria-label="Поиск по имени или ID"
            />
          </div>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {loading ? (
          <div className="flex flex-col gap-1">
            {["a", "b", "c", "d"].map((key) => (
              <Skeleton key={key} className="h-20 rounded-lg" />
            ))}
          </div>
        ) : !page || page.items.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-6 py-16 text-center">
            <Flag className="size-8 text-muted-foreground" />
            <p className="font-medium">Жалоб нет</p>
            <p className="text-muted-foreground text-sm">По выбранным фильтрам ничего не нашлось.</p>
          </div>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {page.items.map((row: ComplaintRow) => (
              <li key={row.id}>
                <button
                  type="button"
                  onClick={() => onSelect(row.id)}
                  className={`flex w-full flex-col gap-1 rounded-lg px-3 py-2.5 text-start hover:bg-muted/60 ${selected === row.id ? "bg-muted" : ""}`}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="font-medium text-sm">{row.reference}</span>
                    <ComplaintStatusBadge status={row.status} />
                  </span>
                  <span className="truncate text-sm" dir="auto">
                    {row.target_name}
                  </span>
                  <span className="flex items-center justify-between gap-2 text-muted-foreground text-xs">
                    <span className="min-w-0 truncate">{reasonLabel(row.reason)}</span>
                    <span className="shrink-0">{date(row.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
