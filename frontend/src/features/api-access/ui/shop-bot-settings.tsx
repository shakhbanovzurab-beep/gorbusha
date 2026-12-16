import { useState } from "react";

import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PhoneInput } from "@/components/ui/phone-input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useAutosave } from "@/hooks/use-autosave";

import type { ApiAccount } from "../domain/contract";
import type { ShopBotSettings, ShopBotSettingsDraft } from "../domain/shop-bot";
import { showActionError } from "../model/use-api-access";
import { useShopBotActions, useShopBotSettings } from "../model/use-shop-bot";

interface FormState {
  enabled: boolean;
  title: string;
  description: string;
  managerUsername: string;
  contactPhone: string;
  paymentTerms: string;
  deliveryTerms: string;
}

const formOf = (settings: ShopBotSettings): FormState => ({
  enabled: settings.enabled,
  title: settings.title,
  description: settings.description,
  managerUsername: settings.managerUsername ? `@${settings.managerUsername}` : "",
  contactPhone: settings.contactPhone,
  paymentTerms: settings.paymentTerms,
  deliveryTerms: settings.deliveryTerms,
});

const draftOf = (form: FormState): ShopBotSettingsDraft => ({
  enabled: form.enabled,
  title: form.title,
  description: form.description,
  manager_username: form.managerUsername.trim() || null,
  contact_phone: form.contactPhone,
  payment_terms: form.paymentTerms,
  delivery_terms: form.deliveryTerms,
});

const MANAGER_REQUIRED = "Укажите Telegram-юзернейм менеджера: без него витрину нельзя включить.";

class MissingManagerUsername extends Error {
  constructor() {
    super(MANAGER_REQUIRED);
  }
}

/** Настройки публичной витрины; включаются только с Telegram-юзернеймом менеджера. */
export function ShopBotSettingsPanel({ account, botUsername }: { account: ApiAccount; botUsername: string | null }) {
  const settings = useShopBotSettings(account);
  if (settings.isPending) return <Skeleton className="h-40 w-full" />;
  if (settings.isError || !settings.data)
    return <p className="text-muted-foreground text-sm">Не удалось получить настройки витрины.</p>;
  return <ShopBotForm account={account} initial={formOf(settings.data)} botUsername={botUsername} />;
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
  const autosave = useAutosave(
    async (raw) => {
      const draft = JSON.parse(raw) as ShopBotSettingsDraft;
      if (draft.enabled && !draft.manager_username) throw new MissingManagerUsername();
      await actions.save.mutateAsync(draft);
    },
    800,
    (_retry, error) => {
      if (error instanceof MissingManagerUsername) toast.error(error.message);
    },
  );
  const set = (patch: Partial<FormState>) => {
    if (patch.enabled && !form.managerUsername.trim()) {
      toast.error(MANAGER_REQUIRED);
      return;
    }
    setForm((current) => {
      const next = { ...current, ...patch };
      autosave.schedule(JSON.stringify(draftOf(next)));
      return next;
    });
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
        <Switch checked={form.enabled} onCheckedChange={(enabled) => set({ enabled })} aria-label="Открыть витрину" />
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="shop-bot-title">Название витрины</Label>
          <Input
            id="shop-bot-title"
            value={form.title}
            maxLength={120}
            onChange={(event) => set({ title: event.target.value })}
            placeholder="ТехноМир"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="shop-bot-manager">Чат менеджера</Label>
          <Input
            id="shop-bot-manager"
            value={form.managerUsername}
            onChange={(event) => set({ managerUsername: event.target.value })}
            placeholder="@manager"
          />
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="shop-bot-description">Описание</Label>
        <Textarea
          id="shop-bot-description"
          value={form.description}
          maxLength={2000}
          rows={2}
          onChange={(event) => set({ description: event.target.value })}
          placeholder="Телефоны, аксессуары и бытовая техника"
        />
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="shop-bot-contact-phone">Телефон</Label>
          <PhoneInput
            id="shop-bot-contact-phone"
            value={form.contactPhone}
            onChange={(contactPhone) => set({ contactPhone })}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="shop-bot-payment">Условия оплаты</Label>
          <Input
            id="shop-bot-payment"
            value={form.paymentTerms}
            onChange={(event) => set({ paymentTerms: event.target.value })}
            placeholder="Оплата при получении"
          />
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="shop-bot-delivery">Условия доставки</Label>
        <Textarea
          id="shop-bot-delivery"
          value={form.deliveryTerms}
          maxLength={1000}
          rows={2}
          onChange={(event) => set({ deliveryTerms: event.target.value })}
          placeholder="Доставка по Москве 1–2 дня"
        />
      </div>

      {botUsername && form.enabled ? (
        <div className="flex justify-center">
          <Button variant="outline" size="sm" asChild>
            <a href={`https://t.me/${botUsername}?start=shop`} target="_blank" rel="noreferrer">
              Открыть витрину
            </a>
          </Button>
        </div>
      ) : null}
    </section>
  );
}
