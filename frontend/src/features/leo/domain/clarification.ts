/*
 * Уточняющий вопрос Leo внутри хода (ADR 0102): вопрос, варианты ответа и итог; тот же run продолжается после ответа.
 */

export type ClarificationStatus = "proposed" | "answered" | "expired" | "superseded";

export interface LeoClarification {
  id: string;
  run_id: string;
  thread_id: string;
  question: string;
  options: string[];
  allow_free_text: boolean;
  status: ClarificationStatus;
  answer: string | null;
  created_at: string;
  expires_at: string;
  answered_at: string | null;
}
