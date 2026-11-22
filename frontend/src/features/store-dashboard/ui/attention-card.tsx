import { PackageX, PencilLine, Plus, Truck } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import type { DashboardReport } from "../model/report";

/** What needs the shop's hand today: unfinished drafts, deliveries on the way and gaps on the shelf. */
export function AttentionCard({ report }: { report: DashboardReport }) {
  const rows = [
    {
      key: "draft",
      label: "Черновики заказов",
      value: report.draftOrders,
      href: "/store/orders",
      icon: PencilLine,
    },
    { key: "shipped", label: "Заказы в пути", value: report.shippedOrders, href: "/store/orders", icon: Truck },
    { key: "out", label: "Товары без остатка", value: report.outOfStock, href: "/store/products", icon: PackageX },
  ];

  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <h2 className="font-medium text-sm">Требует внимания</h2>
      <ul className="flex flex-col divide-y">
        {rows.map(({ key, label, value, href, icon: Icon }) => (
          <li key={key}>
            <Link
              href={href}
              className="flex items-center gap-3 py-2.5 text-sm transition-colors hover:text-foreground"
            >
              <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <span className="min-w-0 flex-1 truncate">{label}</span>
              <span className={value > 0 ? "font-semibold tabular-nums" : "text-muted-foreground tabular-nums"}>
                {integer(value)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <Button asChild className="mt-auto w-full">
        <Link href="/store/products">
          <Plus />
          Собрать новый заказ
        </Link>
      </Button>
    </Card>
  );
}
