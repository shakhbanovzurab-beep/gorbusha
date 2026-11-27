"use client";

import * as React from "react";

import { ChartColumn, Table2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import type { ChartArtifact } from "../../domain/artifacts";
import { ChartPlot } from "./chart-plot";
import { ChartTable } from "./chart-table";

/*
 * График в ответе Leo (AG-D10): строки посчитал инструмент, кабинет только рисует. У каждого
 * графика есть таблица с теми же строками; числа и даты берут локаль ответа.
 */

export function LeoChart({ chart }: { readonly chart: ChartArtifact }) {
  const t = useTranslations("leo");
  const [asTable, setAsTable] = React.useState(false);
  return (
    <figure className="flex flex-col gap-2 rounded-lg border p-3">
      <figcaption className="flex items-center justify-between gap-2">
        <span className="font-medium text-sm">{chart.alt}</span>
        <Button
          variant="ghost"
          size="icon-sm"
          className="shrink-0 text-muted-foreground"
          aria-label={asTable ? t("chart.showChart") : t("chart.showTable")}
          title={asTable ? t("chart.showChart") : t("chart.showTable")}
          onClick={() => setAsTable((value) => !value)}
        >
          {asTable ? <ChartColumn /> : <Table2 />}
        </Button>
      </figcaption>
      {asTable ? (
        <ChartTable spec={chart.spec} caption={chart.alt} />
      ) : (
        <ChartPlot spec={chart.spec} label={chart.alt} />
      )}
    </figure>
  );
}
