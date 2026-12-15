"use client";

import { useState } from "react";

import { cn } from "cn";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Field, FieldGroup } from "@/components/ui/field";
import { FieldLabel } from "@/components/ui/field-text";
import { Input } from "@/components/ui/input";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

import { LABEL_COLORS, LABEL_DOT } from "../../domain/places";
import type { LabelColor } from "../../domain/types";

export type LabelRequest = {
  title: string;
  /** Подпись единственной кнопки: «Добавить» для новой метки, «Сохранить» для существующей. */
  submitLabel: string;
  name: string;
  color: LabelColor;
  onSubmit: (name: string, color: LabelColor) => void;
};

/** Название и цвет метки: новой или существующей; одна кнопка во всю ширину, закрыть — крестиком. */
export function LabelDialog({ request, onClose }: { request: LabelRequest | null; onClose: () => void }) {
  const t = useTranslations("mail.labels");
  return (
    <Dialog open={request !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-sm">
        {request ? (
          <form
            className="flex flex-col gap-4"
            action={(data) => {
              const name = String(data.get("name") ?? "").trim();
              const color = String(data.get("color") ?? request.color) as LabelColor;
              if (!name) return;
              request.onSubmit(name, color);
              onClose();
            }}
          >
            <DialogHeader className="text-center">
              <DialogTitle className="text-xl">{request.title}</DialogTitle>
            </DialogHeader>
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="mail-label-name">{t("name")}</FieldLabel>
                <Input
                  id="mail-label-name"
                  name="name"
                  defaultValue={request.name}
                  maxLength={60}
                  required
                  autoComplete="off"
                />
              </Field>
              <ColorField initial={request.color} />
            </FieldGroup>
            <Button type="submit" size="lg" className="w-full">
              {request.submitLabel}
            </Button>
          </form>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

function ColorField({ initial }: { initial: LabelColor }) {
  const t = useTranslations("mail.labels");
  const [color, setColor] = useState<LabelColor>(initial);
  return (
    <Field>
      <FieldLabel>{t("color")}</FieldLabel>
      <input type="hidden" name="color" value={color} />
      <ToggleGroup
        type="single"
        value={color}
        onValueChange={(value) => (value ? setColor(value as LabelColor) : undefined)}
        className="flex-wrap justify-start"
      >
        {LABEL_COLORS.map((item) => (
          <ToggleGroupItem key={item} value={item} aria-label={t(`colors.${item}`)} className="size-8 p-0">
            <span className={cn("size-3.5 rounded-full", LABEL_DOT[item])} />
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </Field>
  );
}
