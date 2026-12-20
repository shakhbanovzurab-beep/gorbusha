"use client";

import { useEffect } from "react";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { applyPwaUpdate } from "../model/pwa-store";
import { usePwa } from "./use-pwa";

/** Offers the waiting service worker to the person instead of reloading under their feet. */
export function PwaRuntime() {
  const t = useTranslations("pwa");
  const { updateAvailable } = usePwa();

  useEffect(() => {
    if (!updateAvailable) {
      toast.dismiss("pwa-update");
      return;
    }
    toast(t("update.ready"), {
      id: "pwa-update",
      duration: Number.POSITIVE_INFINITY,
      action: { label: t("update.action"), onClick: applyPwaUpdate },
    });
  }, [updateAvailable, t]);

  return null;
}
