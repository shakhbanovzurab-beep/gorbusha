import { CircleAlert } from "lucide-react";
import { useTranslations } from "use-intl";

import { Alert, AlertDescription } from "@/components/ui/alert";

type Known =
  | "leo_consent_required"
  | "leo_model_role_unconfigured"
  | "leo_token_limit"
  | "leo_model_failed"
  | "leo_answer_truncated"
  | "leo_invalid_answer"
  | "document_unreadable"
  | "document_too_large";
const KNOWN = new Set<string>([
  "leo_consent_required",
  "leo_model_role_unconfigured",
  "leo_token_limit",
  "leo_model_failed",
  "leo_answer_truncated",
  "leo_invalid_answer",
  "document_unreadable",
  "document_too_large",
]);

/** Почему Leo не ответил — с тем, что человек может сделать: согласие, лимит, другой файл. */
export function LeoError({ error }: { error: unknown }) {
  const t = useTranslations("mailAssist.leoErrors");
  const code = (error as { code?: string } | null)?.code ?? "";
  return (
    <Alert variant="destructive">
      <CircleAlert />
      <AlertDescription>{t(KNOWN.has(code) ? (code as Known) : "unknown")}</AlertDescription>
    </Alert>
  );
}
