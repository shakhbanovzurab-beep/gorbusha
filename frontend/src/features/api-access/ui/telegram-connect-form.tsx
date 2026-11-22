import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import type { ApiAccount, TelegramDraft, WebhookEvent } from "../domain/contract";
import { eventsFor } from "../domain/profile";
import { showActionError, useApiAccessActions } from "../model/use-api-access";

/** Подключение бота: токен, чат, способ получения событий и сам список событий. */
export function TelegramConnectForm({ account, onDone }: { account: ApiAccount; onDone: () => void }) {
  const [token, setToken] = useState("");
  const [chatId, setChatId] = useState("");
  const [mode, setMode] = useState<"webhook" | "polling">("webhook");
  const [events, setEvents] = useState<WebhookEvent[]>(() => eventsFor(account).map((item) => item.event));
  const actions = useApiAccessActions(account, showActionError);
  const selected = new Set(events);

  const toggle = (event: WebhookEvent) =>
    setEvents(selected.has(event) ? events.filter((item) => item !== event) : [...events, event]);

  const submit = () => {
    const draft: TelegramDraft = { botToken: token.trim(), chatId: chatId.trim(), events, mode };
    actions.connectTelegram.mutate(draft, { onSuccess: onDone });
  };

  return (
    <div className="flex flex-col gap-4 rounded-xl border p-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5 sm:col-span-2">
          <Label htmlFor="tg-token">Токен бота</Label>
          <Input
            id="tg-token"
            type="password"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            placeholder="123456789:AAH…"
            autoComplete="off"
          />
          <span className="text-muted-foreground text-xs">
            Получите у @BotFather. Токен хранится в зашифрованном виде и не показывается после сохранения.
          </span>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="tg-chat">Чат для событий</Label>
          <Input
            id="tg-chat"
            value={chatId}
            onChange={(event) => setChatId(event.target.value)}
            placeholder="-1002418570032"
            inputMode="numeric"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label>Способ получения</Label>
          <Select value={mode} onValueChange={(value) => setMode(value as "webhook" | "polling")}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="webhook">Вебхук (быстрее)</SelectItem>
              <SelectItem value="polling">Опрос (без домена)</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 font-medium text-sm">Что присылать в чат</legend>
        {eventsFor(account).map((item) => (
          <div key={item.event} className="flex items-start gap-2.5 text-sm">
            <Checkbox
              checked={selected.has(item.event)}
              onCheckedChange={() => toggle(item.event)}
              aria-label={item.label}
            />
            <button type="button" className="flex flex-col text-start" onClick={() => toggle(item.event)}>
              <span>{item.label}</span>
              <span className="font-mono text-muted-foreground text-xs">{item.event}</span>
            </button>
          </div>
        ))}
      </fieldset>
      <Button
        type="button"
        onClick={submit}
        disabled={actions.connectTelegram.isPending || !token.trim() || !chatId.trim() || events.length === 0}
      >
        Подключить бота
      </Button>
    </div>
  );
}
