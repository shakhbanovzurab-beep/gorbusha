import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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

import type { ApiAccount, WebhookDraft, WebhookEndpoint, WebhookEvent } from "../domain/contract";
import { eventsFor } from "../domain/profile";
import { showActionError, useApiAccessActions } from "../model/use-api-access";

/** Новый вебхук: адрес получателя и события, на которые он подписан. */
export function WebhookDialog({
  open,
  account,
  onClose,
  onCreated,
}: {
  open: boolean;
  account: ApiAccount;
  onClose: () => void;
  onCreated: (endpoint: WebhookEndpoint) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => (next ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        <WebhookForm account={account} onClose={onClose} onCreated={onCreated} />
      </DialogContent>
    </Dialog>
  );
}

function WebhookForm({
  account,
  onClose,
  onCreated,
}: {
  account: ApiAccount;
  onClose: () => void;
  onCreated: (endpoint: WebhookEndpoint) => void;
}) {
  const [url, setUrl] = useState("");
  const [description, setDescription] = useState("");
  const [events, setEvents] = useState<WebhookEvent[]>(["order.created"]);
  const actions = useApiAccessActions(account, showActionError);
  const catalogue = eventsFor(account);
  const valid = /^https?:\/\/.+/.test(url.trim()) && events.length > 0;
  const selected = new Set(events);

  const toggle = (event: WebhookEvent) =>
    setEvents(selected.has(event) ? events.filter((item) => item !== event) : [...events, event]);

  const submit = () => {
    const draft: WebhookDraft = { url: url.trim(), description: description.trim(), events };
    actions.createWebhook.mutate(draft, {
      onSuccess: (endpoint) => {
        onCreated(endpoint);
        onClose();
      },
    });
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle>Новый вебхук</DialogTitle>
        <DialogDescription>
          Платформа отправит POST с JSON и подписью в заголовке X-Gorbusha-Signature. Ответ 2xx считается доставкой.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="webhook-url">Адрес</Label>
          <Input
            id="webhook-url"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            placeholder="https://example.com/hooks/gorbusha"
            inputMode="url"
            autoFocus
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="webhook-description">Описание</Label>
          <Input
            id="webhook-description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Например, заказы в ERP"
          />
        </div>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 font-medium text-sm">События</legend>
          {catalogue.map((item) => (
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
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button type="button" onClick={submit} disabled={!valid || actions.createWebhook.isPending}>
          Создать вебхук
        </Button>
      </DialogFooter>
    </>
  );
}
