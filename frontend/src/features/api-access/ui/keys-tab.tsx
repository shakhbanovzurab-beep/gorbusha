import { useState } from "react";

import { KeyRound, Pencil, Plus, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";

import type { ApiAccount, ApiKey, CreatedApiKey } from "../domain/contract";
import { keyTone, minutesAgo, moment } from "../domain/format";
import { scopeLabel } from "../domain/scopes";
import { showActionError, useApiAccessActions, useApiKeys } from "../model/use-api-access";
import { ConfirmAction } from "./confirm-action";
import { KeyDialog } from "./key-dialog";
import { SecretDialog } from "./secret-dialog";

const STATUS_LABEL: Record<ApiKey["status"], string> = {
  active: "Активен",
  revoked: "Отозван",
  expired: "Истёк",
};

function KeyRow({
  item,
  onEdit,
  onRevoke,
  onDelete,
}: {
  item: ApiKey;
  onEdit: () => void;
  onRevoke: () => void;
  onDelete: () => void;
}) {
  const shown = item.scopes.slice(0, 3);
  return (
    <li className="flex flex-col gap-2 py-3 sm:flex-row sm:items-start sm:gap-3">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-medium text-sm">{item.name}</span>
          <Badge variant="outline" className="rounded-md font-normal">
            {item.environment === "live" ? "Рабочий" : "Тестовый"}
          </Badge>
          <span className={`rounded-md border px-1.5 py-0.5 text-xs ${keyTone(item.status)}`}>
            {STATUS_LABEL[item.status]}
          </span>
        </div>
        <span className="font-mono text-muted-foreground text-xs">{item.prefix}</span>
        <div className="flex flex-wrap gap-1">
          {shown.map((scope) => (
            <Badge key={scope} variant="secondary" className="font-normal text-xs">
              {scopeLabel(scope)}
            </Badge>
          ))}
          {item.scopes.length > shown.length ? (
            <Badge variant="secondary" className="font-normal text-xs">
              +{item.scopes.length - shown.length}
            </Badge>
          ) : null}
        </div>
        <span className="text-muted-foreground text-xs">
          Создан {moment(item.createdAt)}
          {item.lastUsedAt ? ` · использован ${minutesAgo(item.lastUsedAt)}` : " · ещё не использован"}
          {` · ${item.requestCount.toLocaleString("ru-RU")} запросов`}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-1 self-end sm:self-auto">
        {item.status === "active" ? (
          <>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label={`Изменить права ${item.name}`}
              onClick={onEdit}
            >
              <Pencil />
            </Button>
            <Button type="button" variant="outline" size="xs" onClick={onRevoke}>
              Отозвать
            </Button>
          </>
        ) : null}
        <Button type="button" variant="ghost" size="icon-sm" aria-label={`Удалить ${item.name}`} onClick={onDelete}>
          <Trash2 />
        </Button>
      </div>
    </li>
  );
}

/** Ключи аккаунта: создание с правами, отзыв, удаление и одноразовый показ секрета. */
export function KeysTab({ account }: { account: ApiAccount }) {
  const keys = useApiKeys(account);
  const actions = useApiAccessActions(account, showActionError);
  const [creating, setCreating] = useState(false);
  const [edited, setEdited] = useState<ApiKey | null>(null);
  const [created, setCreated] = useState<CreatedApiKey | null>(null);
  const [revoking, setRevoking] = useState<ApiKey | null>(null);
  const [deleting, setDeleting] = useState<ApiKey | null>(null);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <p className="text-muted-foreground text-sm">
          Ключ даёт внешнему сервису доступ только к выбранным правам. Секрет показывается один раз.
        </p>
        <Button type="button" size="sm" className="w-full shrink-0 sm:w-auto" onClick={() => setCreating(true)}>
          <Plus data-icon="inline-start" />
          Создать ключ
        </Button>
      </div>

      {keys.isPending ? <Skeleton className="h-24 w-full" /> : null}
      {keys.isError ? (
        <div className="flex items-center justify-between gap-3 rounded-lg border border-dashed p-3 text-sm">
          <span className="text-muted-foreground">Не удалось загрузить ключи.</span>
          <Button type="button" variant="outline" size="sm" onClick={() => void keys.refetch()}>
            Повторить
          </Button>
        </div>
      ) : null}
      {keys.data && keys.data.length === 0 ? (
        <Empty className="border border-dashed py-8">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <KeyRound />
            </EmptyMedia>
            <EmptyTitle>Ключей пока нет</EmptyTitle>
            <EmptyDescription>Создайте первый ключ, чтобы подключить бота, CRM или AI-агента.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : null}
      {keys.data && keys.data.length > 0 ? (
        <ul className="divide-y">
          {keys.data.map((item) => (
            <KeyRow
              key={item.id}
              item={item}
              onEdit={() => setEdited(item)}
              onRevoke={() => setRevoking(item)}
              onDelete={() => setDeleting(item)}
            />
          ))}
        </ul>
      ) : null}

      <KeyDialog
        open={creating || edited !== null}
        account={account}
        edited={edited}
        onClose={() => {
          setCreating(false);
          setEdited(null);
        }}
        onCreated={(key) => {
          setCreating(false);
          setCreated(key);
        }}
      />
      <SecretDialog created={created} onClose={() => setCreated(null)} />
      <ConfirmAction
        open={revoking !== null}
        title="Отозвать ключ?"
        description="Все сервисы с этим ключом сразу получат отказ. Отозванный ключ нельзя включить обратно."
        confirmLabel="Отозвать"
        onClose={() => setRevoking(null)}
        onConfirm={() => {
          if (revoking) actions.revokeKey.mutate(revoking.id);
          setRevoking(null);
        }}
      />
      <ConfirmAction
        open={deleting !== null}
        title="Удалить ключ?"
        description="Ключ исчезнет из списка, а его запросы останутся в журнале для аудита."
        confirmLabel="Удалить"
        onClose={() => setDeleting(null)}
        onConfirm={() => {
          if (deleting) actions.deleteKey.mutate(deleting.id);
          setDeleting(null);
        }}
      />
    </div>
  );
}
