"use client";

import { useEffect, useRef, useState } from "react";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useAutosave } from "@/hooks/use-autosave";

import { useAccount, useAccountActions } from "../../model/account";
import { SettingsRow } from "../settings-row";

interface Draft {
  profile: string;
  address: string;
  contactName: string;
  phone: string;
  telegramUsername: string;
}

const EMPTY: Draft = { profile: "", address: "", contactName: "", phone: "", telegramUsername: "" };

/** The store card suppliers read: description, pavilion, contact and Telegram. */
export function StoreProfileFields({ scope }: { scope: "store" }) {
  const t = useTranslations("settings");
  const account = useAccount(scope);
  const save = useAccountActions(scope).storeProfile;
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const loaded = useRef(false);
  const autosave = useAutosave(async (value) => {
    await save.mutateAsync(JSON.parse(value) as Draft);
  });

  useEffect(() => {
    if (loaded.current || !account.data) return;
    loaded.current = true;
    setDraft({
      profile: account.data.store?.profile ?? "",
      address: account.data.address,
      contactName: account.data.contact_name,
      phone: account.data.phone,
      telegramUsername: account.data.store?.telegram_username ?? "",
    });
  }, [account.data]);

  const update = (patch: Partial<Draft>) => {
    setDraft((current) => {
      const next = { ...current, ...patch };
      autosave.schedule(JSON.stringify(next));
      return next;
    });
  };

  return (
    <div className="flex flex-col">
      <SettingsRow
        title={t("profile.storeDescription")}
        description={t("profile.storeDescriptionHint")}
        htmlFor="store-description"
      >
        <Textarea
          id="store-description"
          value={draft.profile}
          maxLength={300}
          rows={3}
          onChange={(event) => update({ profile: event.target.value })}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow
        title={t("profile.storeAddress")}
        description={t("profile.storeAddressHint")}
        htmlFor="store-address"
      >
        <Input
          id="store-address"
          value={draft.address}
          maxLength={300}
          onChange={(event) => update({ address: event.target.value })}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow
        title={t("profile.storeContact")}
        description={t("profile.storeContactHint")}
        htmlFor="store-contact"
      >
        <Input
          id="store-contact"
          value={draft.contactName}
          maxLength={120}
          onChange={(event) => update({ contactName: event.target.value })}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow title={t("profile.storePhone")} description={t("profile.storePhoneHint")} htmlFor="store-phone">
        <Input
          id="store-phone"
          type="tel"
          value={draft.phone}
          maxLength={40}
          onChange={(event) => update({ phone: event.target.value })}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow
        title={t("profile.storeTelegram")}
        description={t("profile.storeTelegramHint")}
        htmlFor="store-telegram"
      >
        <Input
          id="store-telegram"
          value={draft.telegramUsername}
          maxLength={128}
          onChange={(event) => update({ telegramUsername: event.target.value })}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <span className="h-4 py-2 text-muted-foreground text-xs" aria-live="polite">
        {autosave.status === "saving" || autosave.status === "pending" ? t("saving") : null}
        {autosave.status === "error" ? t("saveFailed") : null}
      </span>
    </div>
  );
}
