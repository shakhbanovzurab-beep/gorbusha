import { Skeleton } from "@/components/ui/skeleton";

import type { ApiAccount } from "../domain/contract";
import { moment } from "../domain/format";
import { useDeliveries } from "../model/use-api-access";

const EVENT_LABEL: Record<string, string> = {
  "catalog.price_changed": "Цена изменилась",
  "catalog.stock_changed": "Остаток изменился",
  "price_list.updated": "Прайс обновлён",
  "order.created": "Новый заказ",
  "order.status_changed": "Статус заказа",
};

/** Последние попытки доставки выбранного вебхука: код ответа, длительность и число повторов. */
export function WebhookDeliveries({ account, endpointId }: { account: ApiAccount; endpointId: string }) {
  const deliveries = useDeliveries(account, endpointId);

  if (deliveries.isPending) return <Skeleton className="h-20 w-full" />;
  if (!deliveries.data || deliveries.data.length === 0)
    return <p className="rounded-lg border border-dashed p-3 text-muted-foreground text-sm">Доставок пока не было.</p>;

  return (
    <div className="overflow-hidden rounded-lg border">
      <table className="w-full text-sm">
        <thead className="bg-muted/40 text-muted-foreground text-xs">
          <tr>
            <th className="px-3 py-1.5 text-start font-medium">Событие</th>
            <th className="px-3 py-1.5 text-start font-medium">Когда</th>
            <th className="px-3 py-1.5 text-end font-medium">Ответ</th>
            <th className="px-3 py-1.5 text-end font-medium">Время</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {deliveries.data.map((item) => (
            <tr key={item.id}>
              <td className="px-3 py-1.5">{EVENT_LABEL[item.event] ?? item.event}</td>
              <td className="px-3 py-1.5 text-muted-foreground text-xs">{moment(item.at)}</td>
              <td className="px-3 py-1.5 text-end">
                <span
                  className={item.status === "failed" ? "text-destructive" : "text-emerald-700 dark:text-emerald-400"}
                >
                  {item.responseStatus ?? "—"}
                  {item.attempts > 1 ? ` · ${item.attempts} попытки` : ""}
                </span>
              </td>
              <td className="px-3 py-1.5 text-end text-muted-foreground text-xs tabular-nums">{item.durationMs} мс</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
