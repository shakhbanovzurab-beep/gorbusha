import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type AutomationSettings = components["schemas"]["CatalogAutomationOut"];
export type AutomationPatch = components["schemas"]["CatalogAutomationIn"];
export type AutomationRun = components["schemas"]["CatalogRunOut"];

export async function readAutomation(): Promise<AutomationSettings> {
  return dataOf(apiClient.GET("/v1/catalog/automation"));
}

export async function updateAutomation(patch: AutomationPatch): Promise<AutomationSettings> {
  return dataOf(apiClient.PATCH("/v1/catalog/automation", { body: patch }));
}

export async function runAutomation(): Promise<AutomationRun> {
  return dataOf(apiClient.POST("/v1/catalog/automation/run"));
}

export async function listAutomationRuns(): Promise<AutomationRun[]> {
  const answer = await dataOf(apiClient.GET("/v1/catalog/automation/runs", { params: { query: { limit: 20 } } }));
  return answer.items;
}
