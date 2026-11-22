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
import type { MarkupKind } from "@/features/prices/domain/markup";

interface ApplyMarkupDialogProps {
  open: boolean;
  count: number;
  onOpenChange: (open: boolean) => void;
  onApply: (markup: { kind: MarkupKind; value: number }) => void;
}

/** A markup for the selected products: it becomes a per-product override and beats every rule. */
export function ApplyMarkupDialog({ open, count, onOpenChange, onApply }: ApplyMarkupDialogProps) {
  const [kind, setKind] = useState<MarkupKind>("percent");
  const [value, setValue] = useState("10");
  const parsed = Number(value.replace(",", "."));
  const valid = Number.isFinite(parsed);

  const submit = () => {
    if (!valid) return;
    onApply({ kind, value: parsed });
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Наценка для выбранных товаров</DialogTitle>
          <DialogDescription>
            {count > 0 ? `Будет изменено товаров: ${count}.` : "Сначала выберите товары в каталоге."} Индивидуальная
            наценка важнее правил.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
            {[
              { key: "percent" as const, label: "Процент" },
              { key: "fixed" as const, label: "Фиксированная сумма" },
            ].map((option) => (
              <button
                key={option.key}
                type="button"
                onClick={() => setKind(option.key)}
                className={
                  kind === option.key
                    ? "rounded-md bg-background px-2 py-1.5 font-medium text-sm shadow-xs"
                    : "rounded-md px-2 py-1.5 text-muted-foreground text-sm hover:text-foreground"
                }
              >
                {option.label}
              </button>
            ))}
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="apply-markup-value">{kind === "percent" ? "Наценка, %" : "Наценка, ₽"}</Label>
            <Input
              id="apply-markup-value"
              type="number"
              inputMode="decimal"
              value={value}
              onChange={(event) => setValue(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") submit();
              }}
            />
          </div>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Отмена
          </Button>
          <Button type="button" onClick={submit} disabled={!valid || count === 0}>
            Применить
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
