"use client";

import { useState } from "react";

import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { usePollingResource } from "@/hooks/use-polling-resource";

import type { AiModel, RoleDefault } from "../domain/contract";
import { COLUMNS, compare, type Sort, type SortKey } from "../domain/models-sort";
import { heldByDefaults } from "../domain/roles";
import { aiModelsResource } from "../model/ai-models-store";
import { AddModelDialog } from "./add-model-dialog";
import { SortHeader } from "./models-table-header";
import { ModelRow } from "./models-table-row";

/** The OpenRouter catalogue: models, prices, use and the switch that opens them to Leo and Studio. */
export function ModelsTable() {
  const state = usePollingResource(aiModelsResource);

  if (state.status === "loading")
    return (
      <Card aria-busy="true">
        <CardHeader>
          <CardTitle className="font-normal">Модели</CardTitle>
          <CardDescription>Каталог OpenRouter.</CardDescription>
        </CardHeader>
        <CardContent>
          <Skeleton className="h-52 rounded-lg" />
        </CardContent>
      </Card>
    );

  if (state.status === "error")
    return (
      <Card>
        <CardHeader>
          <CardTitle className="font-normal">Модели</CardTitle>
          <CardDescription className="text-destructive">{state.message}</CardDescription>
        </CardHeader>
      </Card>
    );

  return <Catalogue models={state.data.models} defaults={state.data.defaults} />;
}

function Catalogue({ models, defaults }: { models: AiModel[]; defaults: RoleDefault[] }) {
  const [sort, setSort] = useState<Sort>({ key: "month_spend", desc: true });
  const rows = models.toSorted((a, b) => compare(a, b, sort));

  function onSort(key: SortKey) {
    setSort((current) =>
      current.key === key ? { key, desc: !current.desc } : { key, desc: key !== "name" && key !== "provider" },
    );
  }

  return (
    <Card>
      <CardHeader className="border-b">
        <CardTitle className="font-normal">Модели</CardTitle>
        <CardDescription>Каталог OpenRouter: модели Leo и транскрибации встреч.</CardDescription>
        <CardAction>
          <AddModelDialog />
        </CardAction>
      </CardHeader>
      <CardContent className="px-0">
        <Table className="[&_td:first-child]:pl-4 [&_td:last-child]:pr-4 [&_th:first-child]:pl-4 [&_th:last-child]:pr-4">
          <TableHeader className="[&_tr]:border-border/50">
            <TableRow className="hover:bg-transparent">
              {COLUMNS.map((column) => (
                <SortHeader key={column.key} column={column} sort={sort} onSort={onSort} />
              ))}
              <TableHead className="h-10 text-right font-normal text-muted-foreground">Включена</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="[&_tr]:border-border/50">
            {rows.length === 0 ? (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={COLUMNS.length + 1} className="h-24 text-center text-muted-foreground">
                  В каталоге пока нет моделей. Добавьте первую по её id в OpenRouter.
                </TableCell>
              </TableRow>
            ) : (
              rows.map((model) => <ModelRow key={model.id} model={model} held={heldByDefaults(defaults, model.id)} />)
            )}
          </TableBody>
        </Table>
      </CardContent>
      <CardFooter className="text-muted-foreground text-xs">
        Модель, которая держит умолчание роли, нельзя выключить — сначала назначьте роли другую.
      </CardFooter>
    </Card>
  );
}
