"use client";

import { Label } from "@/components/ui/label";

import type { AiModel, RoleDefault } from "../domain/contract";
import { defaultOf } from "../domain/roles";
import { chooseRoleModel, openRouterSource } from "../model/role-models";
import { OpenRouterModelPicker } from "./openrouter-model-picker";

/** Модель, которая дочитывает прайс-листы поставщиков и магазинов там, где правила не справились. */
export function PriceImportModelField({ models, defaults }: { models: AiModel[]; defaults: RoleDefault[] }) {
  const current = defaultOf(defaults, "price_import");
  const model = current ? models.find((item) => item.id === current.model_id) : undefined;
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Label htmlFor="price-import-model" className="text-xs">
        Импорт прайсов
      </Label>
      <OpenRouterModelPicker
        id="price-import-model"
        label="Модель импорта прайсов"
        source={openRouterSource("text")}
        selected={model ? { openrouterId: model.openrouter_id, name: model.name } : null}
        onPick={(id) => (id ? void chooseRoleModel("price_import", id) : undefined)}
      />
    </div>
  );
}
