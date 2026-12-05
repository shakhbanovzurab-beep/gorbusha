import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { StoreMarkup, StoreMarkupKind } from "../domain/markup";

export interface StoreMarkupDraft {
  kind: StoreMarkupKind;
  value: number;
}

type RawMarkup = { kind: string; value: string | number };

const markupOf = (raw: RawMarkup): StoreMarkup => ({
  kind: raw.kind === "fixed" ? "fixed" : "percent",
  value: Number(raw.value),
});

export const storeMarkupApi = {
  get: async (): Promise<StoreMarkup> => markupOf(await dataOf(apiClient.GET("/v1/store/markup"))),
  set: async (draft: StoreMarkupDraft): Promise<StoreMarkup> =>
    markupOf(await dataOf(apiClient.PUT("/v1/store/markup", { body: draft }))),
};
