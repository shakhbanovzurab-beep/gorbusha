"use client";

import { lazy, Suspense, useEffect, useMemo, useState } from "react";

import { Card } from "@/components/ui/card";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { catalogAnalytics } from "../model/catalog-analytics";
import { type CatalogAnalyticsSummary, readCatalogAnalytics } from "../model/catalog-api";
import { AnalyticsCard, KpiCard } from "./analytics-card";
import { integer, money } from "./format";
import { RechartsProvider } from "./recharts-provider";

const PriceBucketsChart = lazy(() =>
  import("./analytics-charts").then((module) => ({ default: module.PriceBucketsChart })),
);
const ModelChart = lazy(() => import("./analytics-charts").then((module) => ({ default: module.ModelChart })));
const CountryChart = lazy(() => import("./analytics-charts").then((module) => ({ default: module.CountryChart })));
const MarginBucketsChart = lazy(() =>
  import("./analytics-charts").then((module) => ({ default: module.MarginBucketsChart })),
);
const CategoryChart = lazy(() => import("./analytics-charts").then((module) => ({ default: module.CategoryChart })));
const CategoryPriceChart = lazy(() =>
  import("./analytics-charts").then((module) => ({ default: module.CategoryPriceChart })),
);
const PriceMarginScatter = lazy(() =>
  import("./analytics-detail").then((module) => ({ default: module.PriceMarginScatter })),
);
const OpportunityTable = lazy(() =>
  import("./analytics-detail").then((module) => ({ default: module.OpportunityTable })),
);
const PriceListWinsChart = lazy(() =>
  import("./analytics-offer-charts").then((module) => ({ default: module.PriceListWinsChart })),
);
const StockChart = lazy(() => import("./analytics-offer-charts").then((module) => ({ default: module.StockChart })));

/** The catalogue's analytical view: prices, models, countries, price lists and where the spread is. */
export function AnalyticsTab({ rows }: { rows: CatalogRow[] }) {
  const [summary, setSummary] = useState<CatalogAnalyticsSummary | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    readCatalogAnalytics()
      .then((answer) => {
        if (alive) setSummary(answer);
      })
      .catch(() => {
        // Без серверных агрегатов графики строятся по загруженному каталогу.
        if (alive) setFailed(true);
      });
    return () => {
      alive = false;
    };
  }, []);

  const data = useMemo(() => catalogAnalytics(rows, summary), [rows, summary]);
  if (rows.length === 0) {
    return (
      <Card className="p-8 text-center">
        <p className="font-medium">Пока нет данных для аналитики</p>
        <p className="mt-1 text-muted-foreground text-sm">Загрузите прайсы, чтобы увидеть цены, маржу и прайс-листы.</p>
      </Card>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard label="Товары" value={integer(data.kpi.products)} hint={`${integer(data.kpi.offers)} предложений`} />
        <KpiCard label="Прайс-листы" value={integer(data.kpi.priceLists)} hint="в объединённом каталоге" />
        <KpiCard label="В наличии" value={integer(data.kpi.inStock)} hint="товаров с остатком" />
        <KpiCard label="Средняя маржа" value={`${data.kpi.averageMargin.toFixed(1)}%`} hint="по текущим наценкам" />
        <KpiCard
          label="Потенциальная экономия"
          value={money(data.kpi.savings)}
          hint="разница между лучшей и максимальной ценой"
        />
      </div>

      {failed ? (
        <Card className="border-dashed px-4 py-3 text-muted-foreground text-sm">
          Серверные итоги по странам и разбросу цен сейчас недоступны — остальные графики построены по каталогу.
        </Card>
      ) : null}

      <Suspense
        fallback={
          <div
            className="flex h-64 items-center justify-center rounded-xl border bg-card text-muted-foreground text-sm"
            role="status"
          >
            Загружаются графики…
          </div>
        }
      >
        <RechartsProvider>
          <div className="grid gap-4 lg:grid-cols-2">
            <AnalyticsCard title="Цены закупки" hint="Сколько товаров в каком ценовом диапазоне.">
              <PriceBucketsChart data={data.prices} />
            </AnalyticsCard>
            <AnalyticsCard title="Модели" hint="Самые широкие модельные линейки в каталоге.">
              <ModelChart data={data.models} />
            </AnalyticsCard>
            <AnalyticsCard title="Страны" hint="Откуда предложения и где чаще всего лучшая цена.">
              <CountryChart data={data.countries} />
            </AnalyticsCard>
            <AnalyticsCard title="Маржинальность" hint="Распределение товаров по марже после наценки.">
              <MarginBucketsChart data={data.margins} />
            </AnalyticsCard>
            <AnalyticsCard title="Категории" hint="Где сосредоточен ассортимент.">
              <CategoryChart data={data.categories} />
            </AnalyticsCard>
            <AnalyticsCard title="Средняя закупка по категориям" hint="Сколько в среднем стоит товар из категории.">
              <CategoryPriceChart data={data.categories} />
            </AnalyticsCard>
            <AnalyticsCard title="Кто выигрывает по цене" hint="Прайс-листы, чьё предложение оказалось лучшим.">
              <PriceListWinsChart data={data.priceLists} />
            </AnalyticsCard>
            <AnalyticsCard title="Наличие" hint="Товары с остатком, без остатка и без данных.">
              <StockChart data={data.stock} />
            </AnalyticsCard>
            <AnalyticsCard title="Цена и маржа" hint="Каждый круг — товар; размер — число предложений.">
              <PriceMarginScatter data={data.scatter} />
            </AnalyticsCard>
          </div>

          <AnalyticsCard
            title="Где есть ценовой разброс"
            hint="Товары с самой большой разницей между лучшей и максимальной ценой."
          >
            <OpportunityTable data={data.opportunities} />
          </AnalyticsCard>
        </RechartsProvider>
      </Suspense>
    </div>
  );
}
