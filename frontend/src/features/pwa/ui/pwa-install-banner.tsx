"use client";

import { useTranslations } from "use-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

import { dismissPwaInstall, installPwa } from "../model/pwa-store";
import { usePwa } from "./use-pwa";

/** A slim invitation to install the cabinet; hidden once installed or dismissed. */
export function PwaInstallBanner() {
  const t = useTranslations("pwa");
  const pwa = usePwa();
  if (pwa.installed || pwa.installDismissed || (!pwa.canInstall && !pwa.iosInstallable)) return null;
  const ios = !pwa.canInstall && pwa.iosInstallable;

  return (
    <Alert className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex min-w-0 flex-col gap-0.5">
        <AlertTitle>{ios ? t("install.iosTitle") : t("install.title")}</AlertTitle>
        <AlertDescription>{ios ? t("install.iosDescription") : t("install.description")}</AlertDescription>
      </div>
      <div className="flex shrink-0 flex-wrap gap-2">
        {ios ? null : (
          <Button size="sm" onClick={() => void installPwa()}>
            {t("install.action")}
          </Button>
        )}
        <Button size="sm" variant="ghost" onClick={dismissPwaInstall}>
          {t("install.later")}
        </Button>
      </div>
    </Alert>
  );
}
