import { catalogCategoryCode, type ProductCategory, productCategoryOf } from "@/features/prices/domain/categories";
import type { MarkupKind, MarkupRule, MarkupScope } from "@/features/prices/domain/markup";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import { catalogRowOf } from "./catalog-mappers";

type MarkupRuleOut = components["schemas"]["MarkupRuleOut"];
type ApiRuleScope = components["schemas"]["MarkupScope"];

function scopeOf(scope: string): MarkupScope {
  return scope === "vendor" ? "supplier" : (scope as MarkupScope);
}

function apiScopeOf(scope: MarkupScope): ApiRuleScope {
  return scope === "supplier" ? "vendor" : scope;
}

function apiTargetOf(rule: Omit<MarkupRule, "id">): string {
  return rule.scope === "category" ? catalogCategoryCode(rule.target as ProductCategory) : rule.target;
}

function ruleOf(row: MarkupRuleOut): MarkupRule {
  return {
    id: row.id,
    scope: scopeOf(row.scope),
    target: row.scope === "category" ? productCategoryOf(row.target) : row.target,
    kind: row.kind as MarkupKind,
    value: Number(row.value),
    active: row.active,
    priority: row.priority,
  };
}

export async function listMarkupRules(): Promise<MarkupRule[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/markup-rules"));
  return page.items.map(ruleOf);
}

export async function createMarkupRule(rule: Omit<MarkupRule, "id">): Promise<MarkupRule> {
  return ruleOf(
    await dataOf(
      apiClient.POST("/v1/catalog/markup-rules", {
        body: {
          scope: apiScopeOf(rule.scope),
          target: apiTargetOf(rule),
          kind: rule.kind,
          value: rule.value,
          active: rule.active,
          priority: rule.priority,
        },
      }),
    ),
  );
}

export async function updateMarkupRule(id: string, rule: Omit<MarkupRule, "id">): Promise<MarkupRule> {
  return ruleOf(
    await dataOf(
      apiClient.PATCH("/v1/catalog/markup-rules/{rule_id}", {
        params: { path: { rule_id: id } },
        body: {
          scope: apiScopeOf(rule.scope),
          target: apiTargetOf(rule),
          kind: rule.kind,
          value: rule.value,
          active: rule.active,
          priority: rule.priority,
        },
      }),
    ),
  );
}

export async function toggleMarkupRule(id: string): Promise<MarkupRule> {
  return ruleOf(
    await dataOf(
      apiClient.POST("/v1/catalog/markup-rules/{rule_id}/toggle", {
        params: { path: { rule_id: id } },
      }),
    ),
  );
}

export async function deleteMarkupRule(id: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/catalog/markup-rules/{rule_id}", {
      params: { path: { rule_id: id } },
    }),
  );
}

export async function setProductOverride(
  key: string,
  kind: MarkupKind,
  value: number,
): Promise<ReturnType<typeof catalogRowOf>> {
  return catalogRowOf(
    await dataOf(
      apiClient.POST("/v1/catalog/products/by-key/override", {
        params: { query: { key } },
        body: { kind, value },
      }),
    ),
  );
}

export async function clearProductOverride(key: string): Promise<ReturnType<typeof catalogRowOf>> {
  return catalogRowOf(
    await dataOf(
      apiClient.DELETE("/v1/catalog/products/by-key/override", {
        params: { query: { key } },
      }),
    ),
  );
}

export async function setBulkOverrides(keys: string[], kind: MarkupKind, value: number): Promise<number> {
  const answer = await dataOf(
    apiClient.POST("/v1/catalog/products/overrides", {
      body: { keys, kind, value },
    }),
  );
  return answer.updated;
}

export async function clearAllOverrides(): Promise<void> {
  await dataOf(apiClient.DELETE("/v1/catalog/products/overrides"));
}
