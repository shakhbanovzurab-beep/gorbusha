"use client";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { useAutosave } from "@/hooks/use-autosave";

import { useAccount, useAccountActions } from "../../model/account";
import { SettingsRow } from "../settings-row";

/** The account's name: one field for every screen, saved when the owner stops typing. */
export function AccountNameField({ role }: { role: "supplier" | "store" }) {
  const t = useTranslations("settings");
  const account = useAccount(role);
  const save = useAccountActions(role).name;
  const name = account.data?.name ?? "";

  const autosave = useAutosave(async (next) => {
    const clean = next.trim();
    if (!clean || clean === account.data?.name) return;
    await save.mutateAsync(clean);
  });

  return (
    <SettingsRow
      title={role === "store" ? t("profile.storeName") : t("profile.companyName")}
      description={role === "store" ? t("profile.storeNameHint") : t("profile.companyNameHint")}
      htmlFor="settings-account-name"
    >
      <div className="flex flex-col gap-1">
        <Input
          key={name}
          id="settings-account-name"
          dir="auto"
          defaultValue={name}
          maxLength={60}
          disabled={account.isPending}
          onChange={(event) => autosave.schedule(event.currentTarget.value)}
          onBlur={(event) => {
            if (!event.currentTarget.value.trim()) event.currentTarget.value = name;
            autosave.flush();
          }}
          className="w-full sm:w-64"
        />
        <span className="h-4 text-muted-foreground text-xs" aria-live="polite">
          {autosave.status === "saving" || autosave.status === "pending" ? t("saving") : null}
          {autosave.status === "error" ? t("saveFailed") : null}
        </span>
      </div>
    </SettingsRow>
  );
}
