"use client";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useAutosave } from "@/hooks/use-autosave";

import { useAccount, useAccountActions } from "../../model/account";
import { SettingsRow } from "../settings-row";

/** Settings › Account › the least order the supplier accepts; the store reads it in the partner card. */
export function SupplierMinOrder({ role }: { role: "supplier" | "store" }) {
  const t = useTranslations("settingsTeam");
  const account = useAccount(role);
  const value = account.data?.supplier?.min_order ?? 0;

  if (account.isPending) {
    return (
      <SettingsRow title={t("minOrder")} description={t("minOrderHint")} htmlFor="supplier-min-order">
        <Skeleton className="h-9 w-32 rounded-md" />
      </SettingsRow>
    );
  }
  if (account.isError || !account.data?.supplier) return null;

  return <MinOrderForm key={value} role={role} value={value} />;
}

function MinOrderForm({ role, value }: { role: "supplier" | "store"; value: number }) {
  const t = useTranslations("settingsTeam");
  const save = useAccountActions(role).minOrder;
  const autosave = useAutosave(async (raw) => {
    const next = Math.max(0, Math.round(Number(raw) || 0));
    if (next === value) return;
    await save.mutateAsync(next);
  });

  return (
    <SettingsRow title={t("minOrder")} description={t("minOrderHint")} htmlFor="supplier-min-order">
      <div className="flex flex-col gap-1">
        <Input
          id="supplier-min-order"
          type="number"
          min={0}
          step={1}
          defaultValue={String(value)}
          onChange={(event) => autosave.schedule(event.target.value)}
          onBlur={(event) => {
            if (!event.currentTarget.value.trim()) event.currentTarget.value = String(value);
            autosave.flush();
          }}
          className="w-32 text-end"
        />
        <span className="h-4 text-muted-foreground text-xs" aria-live="polite">
          {autosave.status === "saving" || autosave.status === "pending" ? t("saving") : null}
          {autosave.status === "error" ? t("minOrderFailed") : null}
        </span>
      </div>
    </SettingsRow>
  );
}
