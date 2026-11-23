"use client";

import { useEffect, useMemo } from "react";

import { buildCatalog } from "@/features/prices/domain/catalog";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { buildStoreRows } from "@/features/store-catalog/model/products";
import { useStoreOrdersStore } from "@/features/store-orders/model/store";

import { dashboardReport } from "../model/report";
import { AttentionCard } from "./attention-card";
import { CategoryCard } from "./category-card";
import { DashboardStats } from "./dashboard-stats";
import { RecentOrders } from "./recent-orders";
import { SpendCard } from "./spend-card";
import { TopSuppliers } from "./top-suppliers";

/** The shop's dashboard: purchasing volume, orders with suppliers and what needs attention today. */
export function DashboardScreen() {
  const orders = useStoreOrdersStore((state) => state.orders);
  const loadOrders = useStoreOrdersStore((state) => state.load);
  const lists = usePricesStore((state) => state.priceLists);
  const products = usePricesStore((state) => state.products);
  const suppliers = usePricesStore((state) => state.suppliers);

  useEffect(() => {
    void loadOrders().catch(() => undefined);
  }, [loadOrders]);

  const report = useMemo(() => {
    const rows = buildStoreRows(buildCatalog(lists, products, suppliers));
    return dashboardReport(orders, rows);
  }, [orders, lists, products, suppliers]);

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Дашборд</h1>

      <SpendCard report={report} />
      <DashboardStats report={report} />

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <RecentOrders report={report} />
        </div>
        <TopSuppliers report={report} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <CategoryCard report={report} />
        <AttentionCard report={report} />
      </div>
    </div>
  );
}
