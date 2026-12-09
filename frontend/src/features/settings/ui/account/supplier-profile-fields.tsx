"use client";

import { useEffect, useRef, useState } from "react";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { useAutosave } from "@/hooks/use-autosave";

import { useAccount, useAccountActions } from "../../model/account";
import { SettingsRow } from "../settings-row";

interface Draft {
  contactName: string;
  phone: string;
  telegramUsername: string;
}

const EMPTY: Draft = { contactName: "", phone: "", telegramUsername: "" };

/** The supplier contacts a store reads in its partner card. */
export function SupplierProfileFields({ scope }: { scope: "supplier" }) {
  const t = useTranslations("settings");
  const account = useAccount(scope);
  const save = useAccountActions(scope).supplierProfile;
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const loaded = useRef(false);
  const autosave = useAutosave(async (value) => {
    await save.mutateAsync(JSON.parse(value) as Draft);
  });

  useEffect(() => {
    if (loaded.current || !account.data) return;
    loaded.current = true;
    setDraft({
      contactName: account.data.contact_name,
      phone: account.data.phone,
      telegramUsername: account.data.supplier?.telegram_username ?? "",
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
        title={t("profile.storeContact")}
        description={t("profile.supplierContactHint")}
        htmlFor="supplier-contact"
      >
        <Input
          id="supplier-contact"
          value={draft.contactName}
          maxLength={120}
          onChange={(event) => update({ contactName: event.target.value })}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow
        title={t("profile.storePhone")}
        description={t("profile.supplierPhoneHint")}
        htmlFor="supplier-phone"
      >
        <Input
          id="supplier-phone"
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
        htmlFor="supplier-telegram"
      >
        <Input
          id="supplier-telegram"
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
