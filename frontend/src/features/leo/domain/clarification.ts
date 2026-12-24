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
  /** Можно выбрать несколько вариантов и добавить свой текст. */
  allow_multiple: boolean;
  status: ClarificationStatus;
  /** Несколько ответов — каждый с новой строки. */
  answer: string | null;
  created_at: string;
  expires_at: string;
  answered_at: string | null;
}

/** Что человек выбрал и дописал. */
export interface ClarificationAnswer {
  choices: string[];
  text: string;
}

export const NO_ANSWER: ClarificationAnswer = { choices: [], text: "" };

type AnswerRule = Pick<LeoClarification, "allow_multiple">;

/** Нажатие на вариант: среди нескольких он добавляется или снимается, единственный заменяет прежний ответ. */
export const withChoice = (rule: AnswerRule, answer: ClarificationAnswer, option: string): ClarificationAnswer => {
  if (!rule.allow_multiple) return { choices: [option], text: "" };
  const choices = answer.choices.includes(option)
    ? answer.choices.filter((choice) => choice !== option)
    : [...answer.choices, option];
  return { ...answer, choices };
};

/** Свой текст: дополняет выбранные варианты, а единственный вариант заменяет. */
export const withText = (rule: AnswerRule, answer: ClarificationAnswer, text: string): ClarificationAnswer => ({
  choices: rule.allow_multiple ? answer.choices : [],
  text,
});

export const isAnswered = (answer: ClarificationAnswer) => answer.choices.length > 0 || answer.text.trim() !== "";
