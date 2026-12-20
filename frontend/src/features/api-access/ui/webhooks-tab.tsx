import { useState } from "react";

import { ChevronDown, ChevronRight, Plus, Send, Trash2, Webhook } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";

import type { ApiAccount, WebhookEndpoint } from "../domain/contract";
import { minutesAgo } from "../domain/format";
import { showActionError, useApiAccessActions, useWebhooks } from "../model/use-api-access";
import { ConfirmAction } from "./confirm-action";
import { WebhookDeliveries } from "./webhook-deliveries";
import { WebhookDialog } from "./webhook-dialog";
import { WebhookSecretDialog } from "./webhook-secret-dialog";

const EVENT_SHORT: Record<string, string> = {
  "catalog.price_changed": "Цена",
  "catalog.stock_changed": "Остаток",
  "price_list.updated": "Прайс",
  "order.created": "Новый заказ",
  "order.status_changed": "Статус",
};

function WebhookRow({
  endpoint,
  expanded,
  account,
  onExpand,
  onDelete,
}: {
  endpoint: WebhookEndpoint;
  expanded: boolean;
  account: ApiAccount;
  onExpand: () => void;
  onDelete: () => void;
}) {
  const actions = useApiAccessActions(account, showActionError);
  const test = () =>
    actions.testWebhook.mutate(endpoint.id, {
      onSuccess: (delivery) => toast.success(`Тестовая доставка: ${delivery.responseStatus ?? "нет ответа"}`),
    });

  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-start gap-3">
        <Button
          type="button"
          variant="ghost"
          size="icon-xs"
          className="mt-1 shrink-0"
          aria-expanded={expanded}
          aria-label={expanded ? "Скрыть доставки" : "Показать доставки"}
          onClick={onExpand}
        >
          {expanded ? <ChevronDown /> : <ChevronRight />}
        </Button>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="truncate font-mono text-sm">{endpoint.url}</span>
          <span className="text-muted-foreground text-xs">{endpoint.description || "Без описания"}</span>
          <div className="flex flex-wrap gap-1">
            {endpoint.events.map((event) => (
              <Badge key={event} variant="secondary" className="font-normal text-xs">
                {EVENT_SHORT[event] ?? event}
              </Badge>
            ))}
          </div>
          <span className="text-muted-foreground text-xs">
            {endpoint.lastDeliveryAt ? `последняя доставка ${minutesAgo(endpoint.lastDeliveryAt)}` : "доставок не было"}
            {endpoint.failureCount > 0 ? ` · ошибок: ${endpoint.failureCount}` : ""}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1 self-end sm:self-auto">
          <Switch
            checked={endpoint.enabled}
            aria-label={endpoint.enabled ? "Приостановить вебхук" : "Включить вебхук"}
            onCheckedChange={(enabled) => actions.toggleWebhook.mutate({ id: endpoint.id, enabled })}
          />
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label="Отправить тестовое событие"
            disabled={actions.testWebhook.isPending}
            onClick={test}
          >
            <Send />
          </Button>
          <Button type="button" variant="ghost" size="icon-sm" aria-label="Удалить вебхук" onClick={onDelete}>
            <Trash2 />
          </Button>
        </div>
      </div>
      {expanded ? (
        <div className="ps-0 sm:ps-9">
          <WebhookDeliveries account={account} endpointId={endpoint.id} />
        </div>
      ) : null}
    </li>
  );
}

/** Вебхуки аккаунта: адреса, события, тестовая отправка и история доставок. */
export function WebhooksTab({ account }: { account: ApiAccount }) {
  const webhooks = useWebhooks(account);
  const actions = useApiAccessActions(account, showActionError);
  const [adding, setAdding] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<WebhookEndpoint | null>(null);
  const [created, setCreated] = useState<WebhookEndpoint | null>(null);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <p className="text-muted-foreground text-sm">
          Платформа сама сообщает об изменениях: JSON, подпись и до трёх повторов при ошибке.
        </p>
        <Button type="button" size="sm" className="w-full shrink-0 sm:w-auto" onClick={() => setAdding(true)}>
          <Plus data-icon="inline-start" />
          Добавить
        </Button>
      </div>

      {webhooks.isPending ? <Skeleton className="h-24 w-full" /> : null}
      {webhooks.data && webhooks.data.length === 0 ? (
        <Empty className="border border-dashed py-8">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <Webhook />
            </EmptyMedia>
            <EmptyTitle>Вебхуков пока нет</EmptyTitle>
            <EmptyDescription>Подпишитесь на заказы или изменение цен — получатель узнает первым.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : null}
      {webhooks.data && webhooks.data.length > 0 ? (
        <ul className="divide-y">
          {webhooks.data.map((endpoint) => (
            <WebhookRow
              key={endpoint.id}
              endpoint={endpoint}
              account={account}
              expanded={expanded === endpoint.id}
              onExpand={() => setExpanded(expanded === endpoint.id ? null : endpoint.id)}
              onDelete={() => setDeleting(endpoint)}
            />
          ))}
        </ul>
      ) : null}

      <WebhookDialog
        open={adding}
        account={account}
        onClose={() => setAdding(false)}
        onCreated={(endpoint) => setCreated(endpoint)}
      />
      <WebhookSecretDialog endpoint={created} onClose={() => setCreated(null)} />
      <ConfirmAction
        open={deleting !== null}
        title="Удалить вебхук?"
        description="Подписка и её история доставок исчезнут. Получатель больше не будет узнавать об изменениях."
        confirmLabel="Удалить"
        onClose={() => setDeleting(null)}
        onConfirm={() => {
          if (deleting) actions.deleteWebhook.mutate(deleting.id);
          setDeleting(null);
        }}
      />
    </div>
  );
}
