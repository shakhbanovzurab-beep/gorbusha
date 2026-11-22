import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import type { ApiAccount, ApiEnvironment, ApiKey, ApiKeyDraft, ApiScope, CreatedApiKey } from "../domain/contract";
import { scopePresets } from "../domain/scopes";
import { showActionError, useApiAccessActions } from "../model/use-api-access";
import { ScopePicker } from "./scope-picker";

const ENVIRONMENTS: { value: ApiEnvironment; label: string }[] = [
  { value: "live", label: "Рабочий" },
  { value: "test", label: "Тестовый" },
];
const LIMITS = [60, 300, 600, 3000];
const EXPIRY: { value: string; label: string }[] = [
  { value: "30", label: "30 дней" },
  { value: "90", label: "90 дней" },
  { value: "365", label: "Год" },
  { value: "never", label: "Без срока" },
];

/** Создание ключа и правка его прав. Секрет показывается один раз — уже после ответа сервера. */
export function KeyDialog({
  open,
  account,
  edited,
  onClose,
  onCreated,
}: {
  open: boolean;
  account: ApiAccount;
  edited: ApiKey | null;
  onClose: () => void;
  onCreated: (key: CreatedApiKey) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => (next ? undefined : onClose())}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <KeyForm account={account} edited={edited} onClose={onClose} onCreated={onCreated} />
      </DialogContent>
    </Dialog>
  );
}

function KeyForm({
  account,
  edited,
  onClose,
  onCreated,
}: {
  account: ApiAccount;
  edited: ApiKey | null;
  onClose: () => void;
  onCreated: (key: CreatedApiKey) => void;
}) {
  const [name, setName] = useState(edited?.name ?? "");
  const [environment, setEnvironment] = useState<ApiEnvironment>(edited?.environment ?? "live");
  const [limit, setLimit] = useState(String(edited?.rateLimitPerMinute ?? 600));
  const [expiry, setExpiry] = useState(edited?.expiresAt ? "90" : "never");
  const [scopes, setScopes] = useState<ApiScope[]>(edited?.scopes ?? []);
  const actions = useApiAccessActions(account, showActionError);
  const pending = actions.createKey.isPending || actions.updateKey.isPending;

  const draft: ApiKeyDraft = {
    name,
    scopes,
    environment,
    rateLimitPerMinute: Number(limit),
    expiresInDays: expiry === "never" ? null : Number(expiry),
  };

  const submit = () => {
    if (edited) {
      actions.updateKey.mutate({ id: edited.id, draft }, { onSuccess: onClose });
      return;
    }
    actions.createKey.mutate(draft, { onSuccess: (created) => onCreated(created) });
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle>{edited ? "Права ключа" : "Новый API-ключ"}</DialogTitle>
        <DialogDescription>
          Ключ работает от имени аккаунта. Выдавайте только те права, которые нужны сервису.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="api-key-name">Название</Label>
          <Input
            id="api-key-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Например, ERP склада"
            autoFocus
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label>Среда</Label>
            <Select value={environment} onValueChange={(value) => setEnvironment(value as ApiEnvironment)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {ENVIRONMENTS.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label>Лимит запросов</Label>
            <Select value={limit} onValueChange={setLimit}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {LIMITS.map((value) => (
                  <SelectItem key={value} value={String(value)}>
                    {value} в минуту
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <Label>Срок действия</Label>
          <Select value={expiry} onValueChange={setExpiry}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {EXPIRY.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-col gap-2">
          <Label>Готовые наборы прав</Label>
          <div className="flex flex-wrap gap-1.5">
            {scopePresets(account).map((preset) => (
              <Button
                key={preset.key}
                type="button"
                size="xs"
                variant="outline"
                onClick={() => setScopes(preset.scopes)}
              >
                {preset.label}
              </Button>
            ))}
          </div>
        </div>

        <ScopePicker account={account} value={scopes} onChange={setScopes} />
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button type="button" onClick={submit} disabled={pending || !name.trim() || scopes.length === 0}>
          {edited ? "Сохранить" : "Создать ключ"}
        </Button>
      </DialogFooter>
    </>
  );
}
