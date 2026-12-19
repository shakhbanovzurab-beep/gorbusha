import { reportOf } from "@/features/admin-dashboard/model/ecosystem";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import { matchesSearch } from "@/lib/search/match";

import type { GlobalSource } from "./types";

const STATUS_LABELS: Record<string, string> = {
  active: "Активен",
  paused: "На паузе",
  pending: "На модерации",
  frozen: "Заблокирован",
  verified: "Проверенный",
  new: "Новый партнёр",
};
const statusLabel = (status: string) => STATUS_LABELS[status] ?? status;

/** The operator dashboard's stores, suppliers and newest orders, searchable from any page. */
export function adminDashboardSource(): GlobalSource {
  return {
    id: "dashboard",
    search: async (query) => {
      const raw = await dataOf(
        apiClient.GET("/v1/admin/analytics/ecosystem", { params: { query: { period: "all" } } }),
      );
      const report = reportOf(raw, "all");
      const stores = report.storeRows
        .filter((row) => matchesSearch(query, [row.name, row.city, statusLabel(row.status)]))
        .map((row) => ({
          id: `store:${row.id}`,
          source: "dashboard" as const,
          title: row.name,
          subtitle: ["Магазин", row.city, statusLabel(row.status)].filter(Boolean).join(" · "),
          href: "/admin/dashboard",
          at: row.lastOrder ?? row.lastSale ?? undefined,
        }));
      const suppliers = report.supplierRows
        .filter((row) =>
          matchesSearch(query, [row.name, row.city, statusLabel(row.status), row.verified ? "Проверен" : ""]),
        )
        .map((row) => ({
          id: `supplier:${row.id}`,
          source: "dashboard" as const,
          title: row.name,
          subtitle: ["Поставщик", row.city, statusLabel(row.status)].filter(Boolean).join(" · "),
          href: "/admin/dashboard",
          at: row.lastOrder ?? row.lastImport ?? undefined,
        }));
      const orders = report.recent
        .filter((row) => matchesSearch(query, [row.number, row.store, row.supplier, row.status]))
        .map((row) => ({
          id: `order:${row.id}`,
          source: "dashboard" as const,
          title: `${row.number} · ${row.store}`,
          subtitle: ["Заказ", row.supplier, row.status].filter(Boolean).join(" · "),
          href: "/admin/dashboard",
          at: new Date(row.createdAt).toISOString(),
        }));
      return [...stores, ...suppliers, ...orders];
    },
  };
}
