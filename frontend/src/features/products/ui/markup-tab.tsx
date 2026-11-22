"use client";

import { useState } from "react";

import { Pencil, Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import type { ProductCategory } from "@/features/prices/domain/categories";
import type { MarkupRule } from "@/features/prices/domain/markup";
import { usePricesStore } from "@/features/prices/model/prices-store";

import { useMarkupStore } from "../model/markup-store";
import { CATEGORY_LABELS, markupLabel, SCOPE_LABELS } from "./format";
import { MarkupRuleDialog } from "./markup-rule-dialog";

/** Markup rules: the general percentage, categories and suppliers, plus the per-product overrides. */
export function MarkupTab() {
  const suppliers = usePricesStore((state) => state.suppliers);
  const rules = useMarkupStore((state) => state.rules);
  const overrides = useMarkupStore((state) => state.overrides);
  const addRule = useMarkupStore((state) => state.addRule);
  const updateRule = useMarkupStore((state) => state.updateRule);
  const removeRule = useMarkupStore((state) => state.removeRule);
  const toggleRule = useMarkupStore((state) => state.toggleRule);
  const clearOverrides = useMarkupStore((state) => state.clearOverrides);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<MarkupRule | null>(null);

  const targetLabel = (rule: MarkupRule) => {
    if (rule.scope === "all") return "Все товары";
    if (rule.scope === "category") return CATEGORY_LABELS[rule.target as ProductCategory] ?? rule.target;
    if (rule.scope === "supplier")
      return suppliers.find((supplier) => supplier.id === rule.target)?.name ?? rule.target;
    return rule.target;
  };
  const overrideCount = Object.keys(overrides).length;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 className="font-semibold text-lg">Правила наценки</h2>
          <p className="text-muted-foreground text-sm">
            Индивидуальная наценка важнее категории, категория — поставщика, поставщик — общего правила.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          onClick={() => {
            setEditing(null);
            setOpen(true);
          }}
        >
          <Plus />
          Добавить правило
        </Button>
      </div>

      <div className="divide-y rounded-xl border bg-card">
        {rules.map((rule) => (
          <div key={rule.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="truncate font-medium text-sm">{targetLabel(rule)}</span>
              <span className="text-muted-foreground text-xs">{SCOPE_LABELS[rule.scope]}</span>
            </div>
            <span className="font-medium text-sm tabular-nums">{markupLabel(rule.kind, rule.value)}</span>
            <Switch
              checked={rule.active}
              onCheckedChange={() => toggleRule(rule.id)}
              aria-label={rule.active ? "Выключить правило" : "Включить правило"}
            />
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Изменить правило"
              onClick={() => {
                setEditing(rule);
                setOpen(true);
              }}
            >
              <Pencil />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Удалить правило"
              onClick={() => removeRule(rule.id)}
            >
              <Trash2 />
            </Button>
          </div>
        ))}
        {rules.length === 0 ? <p className="px-4 py-6 text-muted-foreground text-sm">Правил пока нет.</p> : null}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3">
        <div className="flex flex-col gap-0.5">
          <span className="font-medium text-sm">Индивидуальные наценки</span>
          <span className="text-muted-foreground text-xs">
            {overrideCount > 0
              ? `Своя наценка у ${overrideCount} товаров — она важнее всех правил.`
              : "Своей наценки нет: цены считаются по правилам."}
          </span>
        </div>
        {overrideCount > 0 ? (
          <Button type="button" variant="outline" size="sm" onClick={clearOverrides}>
            Снять все
          </Button>
        ) : null}
      </div>

      <MarkupRuleDialog
        open={open}
        rule={editing}
        suppliers={suppliers}
        onOpenChange={setOpen}
        onSave={(rule) => {
          if (editing) updateRule(editing.id, rule);
          else addRule(rule);
        }}
      />
    </div>
  );
}
