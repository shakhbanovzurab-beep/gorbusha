import { FileText, Inbox, PackageX, Store, Truck } from "lucide-react";

import { Card } from "@/components/ui/card";
import { integer } from "@/features/store-portal/domain/format";

import type { EcosystemReport } from "../model/ecosystem-types";

/** What the operator should look at today across both sides of the platform. */
export function AttentionCard({ report }: { report: EcosystemReport }) {
  const rows = [
    {
      key: "incoming",
      label: "Новые заказы магазинов",
      hint: "ждут подтверждения поставщика",
      value: report.attention.newIncoming,
      icon: Inbox,
    },
    {
      key: "drafts",
      label: "Черновики закупок",
      hint: "не отправлены поставщикам",
      value: report.attention.drafts,
      icon: FileText,
    },
    {
      key: "transit",
      label: "Заказы в пути",
      hint: "ожидают приёмки",
      value: report.attention.inTransit,
      icon: Truck,
    },
    {
      key: "stock",
      label: "Товары без остатка",
      hint: "нет в наличии у поставщиков",
      value: report.attention.outOfStock,
      icon: PackageX,
    },
    {
      key: "paused",
      label: "Магазины на паузе",
      hint: "не заказывают",
      value: report.attention.pausedStores,
      icon: Store,
    },
  ];

  return (
    <Card className="flex flex-col gap-3 p-5 shadow-xs">
      <div>
        <h2 className="font-medium text-sm">Требует внимания</h2>
        <p className="text-muted-foreground text-xs">Операционные сигналы по обеим сторонам платформы.</p>
      </div>
      <ul className="flex flex-col divide-y">
        {rows.map(({ key, label, hint, value, icon: Icon }) => (
          <li key={key} className="flex items-center gap-3 py-2.5">
            <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm">{label}</p>
              <p className="truncate text-muted-foreground text-xs">{hint}</p>
            </div>
            <span className={value > 0 ? "font-semibold tabular-nums" : "text-muted-foreground tabular-nums"}>
              {integer(value)}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
