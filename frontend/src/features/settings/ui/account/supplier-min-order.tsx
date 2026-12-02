"use client";

import { useEffect, useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";

import { useAccount, useTeamActions } from "../../model/team";
import { SettingsRow } from "../settings-row";

/** Settings › Account › the least order the supplier accepts; the store reads it in the partner card. */
export function SupplierMinOrder({ role }: { role: "supplier" | "store" }) {
  const t = useTranslations("settingsTeam");
  const account = useAccount(role);
  const save = useTeamActions(role).minOrder;
  const value = account.data?.supplier?.min_order ?? 0;
  const [amount, setAmount] = useState("");

  useEffect(() => {
    if (account.data) setAmount(String(account.data.supplier?.min_order ?? 0));
  }, [account.data]);

  if (account.isPending) {
    return (
      <SettingsRow title={t("minOrder")} description={t("minOrderHint")} htmlFor="supplier-min-order">
        <Skeleton className="h-9 w-32 rounded-md" />
      </SettingsRow>
    );
  }
  if (account.isError || !account.data?.supplier) return null;

  return (
    <SettingsRow title={t("minOrder")} description={t("minOrderHint")} htmlFor="supplier-min-order">
      <div className="flex items-center gap-2">
        <Input
          id="supplier-min-order"
          type="number"
          min={0}
          step={1}
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
          className="w-28 text-end sm:w-32"
        />
        <Button
          type="button"
          disabled={save.isPending || amount === String(value)}
          onClick={() => save.mutate(Math.max(0, Math.round(Number(amount) || 0)))}
        >
          {save.isPending ? t("saving") : t("minOrderSave")}
        </Button>
      </div>
    </SettingsRow>
  );
}
