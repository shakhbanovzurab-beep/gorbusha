"use client";

import { useEffect, useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import { useTeamActions } from "../../model/team";
import { SettingsGroup } from "../settings-row";

/** Settings › Team › the least order the supplier accepts; the store reads it in the partner card. */
export function SupplierMinOrder({
  role,
  value,
}: {
  role: "supplier" | "store" | null;
  value: number;
}) {
  const t = useTranslations("settingsTeam");
  const [amount, setAmount] = useState(String(value));
  useEffect(() => setAmount(String(value)), [value]);
  const save = useTeamActions(role).minOrder;

  return (
    <SettingsGroup title={t("minOrder")}>
      <div className="flex flex-wrap items-start gap-3 py-4">
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <Input
            id="supplier-min-order"
            type="number"
            min={0}
            step={1}
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            className="max-w-44"
          />
          <p className="text-muted-foreground text-sm">{t("minOrderHint")}</p>
        </div>
        <Button
          type="button"
          disabled={save.isPending || amount === String(value)}
          onClick={() => save.mutate(Math.max(0, Math.round(Number(amount) || 0)))}
        >
          {save.isPending ? t("saving") : t("minOrderSave")}
        </Button>
      </div>
    </SettingsGroup>
  );
}
