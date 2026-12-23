"use client";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";

import { isOnDemand, useOnDemand, useSetOnDemand } from "../model/on-demand";
import { SettingSwitch } from "./setting-switch";

/** Settings › Tools, a store only: the suppliers' goods in the store's own showcase. */
export function OnDemandSwitch() {
  const t = useTranslations("settings");
  const tools = useOnDemand();
  const save = useSetOnDemand();
  const enabled = save.isPending ? save.variables : isOnDemand(tools.data);

  return (
    <SettingSwitch
      id="module-on-demand"
      checked={enabled}
      disabled={!tools.isSuccess || save.isPending}
      onCheckedChange={(next) => save.mutate(next, { onError: () => toast.error(t("tools.onDemand.failed")) })}
      title={
        <span className="inline-flex flex-wrap items-center gap-2">
          {t("tools.onDemand.title")}
          <Badge variant="secondary">{t("tools.onDemand.beta")}</Badge>
        </span>
      }
      description={t("tools.onDemand.description")}
    />
  );
}
