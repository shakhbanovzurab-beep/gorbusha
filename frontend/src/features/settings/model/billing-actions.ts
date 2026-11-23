"use client";

import { toast } from "sonner";

import { apiErrorDescription } from "@/lib/api/error-description";

import { settingsApi } from "../api/settings-api";
import type { UsageWords } from "./words";

/** Starts buying a pack of extra frontier tokens on the payment provider's checkout page. */
export async function buyTokenPack(packId: string, t: UsageWords) {
  try {
    const { url } = await settingsApi.topUp({ pack_id: packId });
    window.location.assign(url);
  } catch (error) {
    toast.error(t("topUp.failed"), { description: apiErrorDescription(error) });
  }
}
