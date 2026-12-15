"use client";

import { useState } from "react";

import type { Editor } from "@tiptap/core";
import { BubbleMenu } from "@tiptap/react/menus";
import { Languages, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { DropdownMenuSub, DropdownMenuSubContent, DropdownMenuSubTrigger } from "@/components/ui/dropdown-menu-sub";
import { Spinner } from "@/components/ui/spinner";
import { LANGUAGES } from "@/lib/language";

import { paragraphs } from "../../domain/compose";
import type { RewriteTask } from "../../domain/types";
import { rewriteText } from "../../model/leo-queries";

type ShortLimit =
  | "leo_consent_required"
  | "leo_model_role_unconfigured"
  | "leo_token_limit"
  | "leo_model_failed"
  | "leo_answer_truncated"
  | "leo_invalid_answer";
const SHORT = new Set<string>([
  "leo_consent_required",
  "leo_model_role_unconfigured",
  "leo_token_limit",
  "leo_model_failed",
  "leo_answer_truncated",
  "leo_invalid_answer",
]);

const TASKS: readonly Exclude<RewriteTask, "translate">[] = [
  "rephrase",
  "fix",
  "structure",
  "formal",
  "friendly",
  "business",
  "softer",
  "confident",
  "shorter",
  "longer",
];

/**
 * Leo над выделенным текстом редактора: переписать, исправить, сменить тон, сократить, расширить, перевести.
 * Результат заменяет выделение; Ctrl+Z возвращает исходный текст.
 */
export function LeoSelectionMenu({ editor }: { editor: Editor }) {
  const t = useTranslations("mailAssist.leo");
  const [busy, setBusy] = useState(false);

  const run = async (task: RewriteTask, language?: string) => {
    const { from, to } = editor.state.selection;
    const text = editor.state.doc.textBetween(from, to, "\n\n");
    if (!text.trim()) return;
    setBusy(true);
    await rewriteText(text, task, language)
      .then((result) => editor.chain().focus().insertContentAt({ from, to }, paragraphs(result)).run())
      .catch((error: unknown) => {
        const code = (error as { code?: string }).code ?? "";
        toast.error(SHORT.has(code) ? t(`limitsShort.${code as ShortLimit}`) : t("failed"));
      })
      .finally(() => setBusy(false));
  };

  return (
    <BubbleMenu editor={editor} options={{ placement: "top-start", offset: 8 }}>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button size="sm" variant="secondary" className="shadow-md" disabled={busy}>
            {busy ? (
              <Spinner data-icon="inline-start" />
            ) : (
              <Sparkles data-icon="inline-start" className="text-primary" />
            )}
            {t("askLeo")}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-56">
          <DropdownMenuGroup>
            {TASKS.map((task) => (
              <DropdownMenuItem key={task} onSelect={() => void run(task)}>
                {t(`tasks.${task}`)}
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuSub>
            <DropdownMenuSubTrigger>
              <Languages />
              {t("tasks.translate")}
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent className="max-h-72 overflow-y-auto">
              {LANGUAGES.map((language) => (
                <DropdownMenuItem key={language.code} onSelect={() => void run("translate", language.code)}>
                  {language.label}
                </DropdownMenuItem>
              ))}
            </DropdownMenuSubContent>
          </DropdownMenuSub>
        </DropdownMenuContent>
      </DropdownMenu>
    </BubbleMenu>
  );
}
