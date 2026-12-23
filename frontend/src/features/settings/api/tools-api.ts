import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { ModulePanel, ModuleToggles } from "../domain/modules";

export type ToolModulesAnswer = { modules: Record<string, boolean> };

const headers = (panel: ModulePanel) => ({
  "X-Portal-Role": panel === "store" ? "store" : "supplier",
});

/** The account's tool switches, shared by every device and member. */
export const toolsApi = {
  get: (panel: ModulePanel): Promise<ToolModulesAnswer> =>
    dataOf(apiClient.GET("/v1/account/tools", { headers: headers(panel) })) as Promise<ToolModulesAnswer>,
  save: (panel: ModulePanel, modules: ModuleToggles): Promise<ToolModulesAnswer> =>
    dataOf(
      apiClient.PUT("/v1/account/tools", {
        headers: headers(panel),
        body: { modules },
      }),
    ) as Promise<ToolModulesAnswer>,
  /** Трансляция ассортимента есть только у магазина; остальные переключатели сервер оставляет как были. */
  saveOnDemand: (enabled: boolean): Promise<ToolModulesAnswer> =>
    dataOf(
      apiClient.PUT("/v1/account/tools", {
        headers: headers("store"),
        body: { modules: { on_demand: enabled } },
      }),
    ) as Promise<ToolModulesAnswer>,
};
