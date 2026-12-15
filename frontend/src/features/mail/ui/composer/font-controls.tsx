"use client";

import type { Editor } from "@tiptap/core";
import { Baseline, Highlighter, Type } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuLabel } from "@/components/ui/dropdown-menu-items";

/** Шрифты, которые есть у получателей на любой системе. */
const FONTS = [
  { key: "sans", value: "Arial, Helvetica, sans-serif" },
  { key: "serif", value: "Georgia, 'Times New Roman', serif" },
  { key: "mono", value: "'Courier New', Courier, monospace" },
  { key: "rounded", value: "Verdana, Geneva, sans-serif" },
] as const;
const SIZES = ["12px", "14px", "16px", "20px", "24px"] as const;
/** Цвета в письме уходят получателю как значения CSS: именованные цвета палитры, читаемые на светлом и тёмном. */
const COLORS = [
  { key: "default", value: null },
  { key: "red", value: "#dc2626" },
  { key: "orange", value: "#ea580c" },
  { key: "green", value: "#16a34a" },
  { key: "blue", value: "#2563eb" },
  { key: "violet", value: "#7c3aed" },
  { key: "gray", value: "#6b7280" },
] as const;
const MARKERS = [
  { key: "none", value: null },
  { key: "yellow", value: "#fef08a" },
  { key: "green", value: "#bbf7d0" },
  { key: "blue", value: "#bfdbfe" },
  { key: "pink", value: "#fbcfe8" },
] as const;

type ColorKey = (typeof COLORS)[number]["key"] | (typeof MARKERS)[number]["key"];

/** Шрифт, размер, цвет текста и фон выделения. */
export function FontControls({ editor }: { editor: Editor }) {
  const t = useTranslations("mailCompose.editor");
  const chain = () => editor.chain().focus();
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={t("font")} title={t("font")}>
            <Type />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuLabel>{t("font")}</DropdownMenuLabel>
          <DropdownMenuGroup>
            {FONTS.map((font) => (
              <DropdownMenuItem key={font.key} onSelect={() => chain().setFontFamily(font.value).run()}>
                <span style={{ fontFamily: font.value }}>{t(`fonts.${font.key}`)}</span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
          <DropdownMenuLabel>{t("size")}</DropdownMenuLabel>
          <DropdownMenuGroup>
            {SIZES.map((size) => (
              <DropdownMenuItem key={size} onSelect={() => chain().setFontSize(size).run()}>
                {size.replace("px", "")}
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
      <Swatches
        label={t("color")}
        icon={<Baseline />}
        items={COLORS}
        name={(key) => t(`colors.${key}`)}
        apply={(value) => (value ? chain().setColor(value).run() : chain().unsetColor().run())}
      />
      <Swatches
        label={t("highlight")}
        icon={<Highlighter />}
        items={MARKERS}
        name={(key) => t(`colors.${key}`)}
        apply={(value) => (value ? chain().setBackgroundColor(value).run() : chain().unsetBackgroundColor().run())}
      />
    </>
  );
}

function Swatches({
  label,
  icon,
  items,
  name,
  apply,
}: {
  label: string;
  icon: React.ReactNode;
  items: readonly { key: ColorKey; value: string | null }[];
  name: (key: ColorKey) => string;
  apply: (value: string | null) => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={label} title={label}>
          {icon}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start">
        <DropdownMenuGroup>
          {items.map((item) => (
            <DropdownMenuItem key={item.key} onSelect={() => apply(item.value)}>
              <span className="size-3.5 rounded-full border" style={{ background: item.value ?? "transparent" }} />
              {name(item.key)}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
