import { useState } from "react";

import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";

import type { ApiAccount } from "../domain/contract";
import type { ShopBotSettings, ShopBotSettingsDraft } from "../domain/shop-bot";
import { showActionError } from "../model/use-api-access";
import { useShopBotActions, useShopBotSettings } from "../model/use-shop-bot";

interface FormState {
  enabled: boolean;
  title: string;
  description: string;
  managerChatId: string;
  contactPhone: string;
  paymentTerms: string;
  deliveryTerms: string;
}

const formOf = (settings: ShopBotSettings, defaultManagerChat: string | null): FormState => ({
  enabled: settings.enabled,
  title: settings.title,
  description: settings.description,
  managerChatId: settings.managerChatId ?? defaultManagerChat ?? "",
  contactPhone: settings.contactPhone,
  paymentTerms: settings.paymentTerms,
  deliveryTerms: settings.deliveryTerms,
});

/** Настройки публичной витрины; включаются только вместе с чатом менеджера. */
export function ShopBotSettingsPanel({
  account,
  defaultManagerChat,
  botUsername,
}: {
  account: ApiAccount;
  defaultManagerChat: string | null;
  botUsername: string | null;
}) {
  const settings = useShopBotSettings(account);
  if (settings.isPending) return <Skeleton className="h-40 w-full" />;
  if (settings.isError || !settings.data)
    return <p className="text-muted-foreground text-sm">Не удалось получить настройки витрины.</p>;
  return (
    <ShopBotForm
      account={account}
      initial={formOf(settings.data, defaultManagerChat)}
      botUsername={botUsername}
    />
  );
}

function ShopBotForm({
  account,
  initial,
  botUsername,
}: {
  account: ApiAccount;
  initial: FormState;
  botUsername: string | null;
}) {
  const [form, setForm] = useState(initial);
  const actions = useShopBotActions(account, showActionError);
  const set = (patch: Partial<FormState>) => setForm((current) => ({ ...current, ...patch }));

  const save = () => {
    if (form.enabled && !form.managerChatId.trim()) {
      toast.error("Укажите чат менеджера: без него витрину нельзя включить.");
      return;
    }
    const draft: ShopBotSettingsDraft = {
      enabled: form.enabled,
      title: form.title,
      description: form.description,
      manager_chat_id: form.managerChatId.trim() || null,
      contact_phone: form.contactPhone,
      payment_terms: form.paymentTerms,
      delivery_terms: form.deliveryTerms,
    };
    actions.save.mutate(draft);
  };

  return (
    <section className="flex flex-col gap-4 rounded-xl border p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <span className="flex items-center gap-2 font-medium text-sm">
            Витрина в Telegram
            <Badge variant="secondary" className="font-normal">
              {form.enabled ? "Открыта" : "Закрыта"}
            </Badge>
          </span>
          <span className="text-muted-foreground text-xs">
            Покупатель видит товары, собирает корзину и оставляет заявку менеджеру.
          </span>
        </div>
        <Switch
          checked={form.enabled}
          onCheckedChange={(enabled) => set({ enabled })}
          aria-label="Открыть витрину"
        />
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1.5">
          <Label>Название витрины</Label>
          <Input
            value={form.title}
            maxLength={120}
            onChange={(event) => set({ title: event.target.value })}
            placeholder="ТехноМир"
          />
        </label>
        <label className="flex flex-col gap-1.5">
          <Label>Чат менеджера</Label>
          <Input
            value={form.managerChatId}
            onChange={(event) => set({ managerChatId: event.target.value })}
            placeholder="-1001234567890"
          />
        </label>
      </div>

      <label className="flex flex-col gap-1.5">
        <Label>Описание</Label>
        <Textarea
          value={form.description}
          maxLength={2000}
          rows={2}
          onChange={(event) => set({ description: event.target.value })}
          placeholder="Телефоны, аксессуары и бытовая техника"
        />
      </label>

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1.5">
          <Label>Телефон</Label>
          <Input
            value={form.contactPhone}
            onChange={(event) => set({ contactPhone: event.target.value })}
            placeholder="+7 999 000-00-00"
          />
        </label>
        <label className="flex flex-col gap-1.5">
          <Label>Условия оплаты</Label>
          <Input
            value={form.paymentTerms}
            onChange={(event) => set({ paymentTerms: event.target.value })}
            placeholder="Оплата при получении"
          />
        </label>
      </div>

      <label className="flex flex-col gap-1.5">
        <Label>Условия доставки</Label>
        <Textarea
          value={form.deliveryTerms}
          maxLength={1000}
          rows={2}
          onChange={(event) => set({ deliveryTerms: event.target.value })}
          placeholder="Доставка по Москве 1–2 дня"
        />
      </label>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted-foreground text-xs">
          В режиме витрины служебные команды бота отключены. Покупателю доступны умный поиск,
          избранное и ассистент; заявки приходят в чат менеджера.
        </p>
        <div className="flex items-center gap-2">
          {botUsername && form.enabled ? (
            <Button variant="outline" size="sm" asChild>
              <a href={`https://t.me/${botUsername}?start=shop`} target="_blank" rel="noreferrer">
                Открыть витрину
              </a>
            </Button>
          ) : null}
          <Button size="sm" onClick={save} disabled={actions.save.isPending}>
            Сохранить
          </Button>
        </div>
      </div>
    </section>
  );
}
