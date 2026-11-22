"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { ProductCategory } from "@/features/prices/domain/categories";
import type { Supplier } from "@/features/prices/domain/contracts";
import type { MarkupKind, MarkupRule, MarkupScope } from "@/features/prices/domain/markup";

import { CATEGORY_LABELS } from "./format";

type RuleScope = Exclude<MarkupScope, "product">;

interface MarkupRuleDialogProps {
  open: boolean;
  rule: MarkupRule | null;
  suppliers: Supplier[];
  onOpenChange: (open: boolean) => void;
  onSave: (rule: Omit<MarkupRule, "id">) => void;
}

const CATEGORIES = Object.keys(CATEGORY_LABELS) as ProductCategory[];

/** The form mounts on every open, so it always starts from the rule being edited or from defaults. */
function MarkupRuleForm({
  rule,
  suppliers,
  onClose,
  onSave,
}: {
  rule: MarkupRule | null;
  suppliers: Supplier[];
  onClose: () => void;
  onSave: (rule: Omit<MarkupRule, "id">) => void;
}) {
  const [scope, setScope] = useState<RuleScope>(rule && rule.scope !== "product" ? rule.scope : "all");
  const [target, setTarget] = useState(
    rule?.target ?? (rule?.scope === "supplier" ? (suppliers[0]?.id ?? "") : "phones"),
  );
  const [kind, setKind] = useState<MarkupKind>(rule?.kind ?? "percent");
  const [value, setValue] = useState(String(rule?.value ?? 10));
  const [active, setActive] = useState(rule?.active ?? true);

  const parsed = Number(value.replace(",", "."));
  const valid = Number.isFinite(parsed) && (scope === "all" || target.length > 0);

  const submit = () => {
    if (!valid) return;
    onSave({
      scope,
      target: scope === "all" ? "all" : target,
      kind,
      value: parsed,
      active,
      priority: rule?.priority ?? (scope === "all" ? 0 : 20),
    });
    onClose();
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle>{rule ? "Изменить правило" : "Новое правило наценки"}</DialogTitle>
        <DialogDescription>
          Более конкретное правило важнее общего: категория важнее поставщика, поставщик — общего правила.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <Label>Область</Label>
          <Select
            value={scope}
            onValueChange={(next) => {
              const nextScope = next as RuleScope;
              setScope(nextScope);
              setTarget(nextScope === "all" ? "all" : nextScope === "category" ? "phones" : (suppliers[0]?.id ?? ""));
            }}
          >
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">Все товары</SelectItem>
                <SelectItem value="category">Категория</SelectItem>
                <SelectItem value="supplier">Поставщик</SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>

        {scope === "category" ? (
          <div className="flex flex-col gap-1.5">
            <Label>Категория</Label>
            <Select value={target} onValueChange={setTarget}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {CATEGORIES.map((category) => (
                    <SelectItem key={category} value={category}>
                      {CATEGORY_LABELS[category]}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
        ) : null}

        {scope === "supplier" ? (
          <div className="flex flex-col gap-1.5">
            <Label>Поставщик</Label>
            <Select value={target} onValueChange={setTarget}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {suppliers.map((supplier) => (
                    <SelectItem key={supplier.id} value={supplier.id}>
                      {supplier.name}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
        ) : null}

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label>Тип</Label>
            <Select value={kind} onValueChange={(next) => setKind(next as MarkupKind)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="percent">Процент</SelectItem>
                  <SelectItem value="fixed">Фиксированная сумма</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="markup-rule-value">{kind === "percent" ? "Значение, %" : "Значение, ₽"}</Label>
            <Input
              id="markup-rule-value"
              type="number"
              value={value}
              onChange={(event) => setValue(event.target.value)}
            />
          </div>
        </div>

        <label className="flex items-center justify-between gap-4 rounded-lg border px-3 py-2.5 text-sm">
          <span>Правило включено</span>
          <Switch checked={active} onCheckedChange={setActive} />
        </label>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button type="button" onClick={submit} disabled={!valid}>
          Сохранить
        </Button>
      </DialogFooter>
    </>
  );
}

/** Adds or edits a markup rule; the target depends on the scope. */
export function MarkupRuleDialog({ open, rule, suppliers, onOpenChange, onSave }: MarkupRuleDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <MarkupRuleForm rule={rule} suppliers={suppliers} onClose={() => onOpenChange(false)} onSave={onSave} />
      </DialogContent>
    </Dialog>
  );
}
