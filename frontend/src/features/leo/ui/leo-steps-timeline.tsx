"use client";

import { type ReactNode, useMemo } from "react";

import { cn } from "cn";
import { BookOpen, Globe, Search, Square, X } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { formatDuration } from "@/i18n/format-units";

import { isLeoActionId, LEO_ACTIONS } from "../domain/actions";
import { groupLabeledSteps, stageKey, stepWords } from "../domain/step-labels";
import { stepMark } from "../domain/step-marks";
import { MIN_VISIBLE_DURATION_MS, type StepGroup } from "../domain/step-summary";
import type { LeoMessage, LeoStep } from "../domain/types";
import { LeoStepSources } from "./leo-step-sources";

type ActionsT = ReturnType<typeof useTranslations<"leoActions">>;
type ToolsT = ReturnType<typeof useTranslations<"leoActionsTools">>;

function translateAction(translator: ActionsT | ToolsT, key: string, count?: number): string {
  const translate = translator as unknown as (key: string, values?: { count: number }) => string;
  return count === undefined ? translate(key) : translate(key, { count });
}

/** Слова шага: точное название инструмента или действия, иначе значимый этап по набору. */
function activityLabel(
  actions: ActionsT,
  tools: ToolsT,
  action: string,
  detail: string | undefined,
  count: number,
): string {
  const words = stepWords(action, detail, count);
  if (tools.has(words.key as Parameters<ToolsT>[0])) return translateAction(tools, words.key, words.count);
  if (actions.has(words.key as Parameters<ActionsT>[0])) return translateAction(actions, words.key, words.count);
  return translateAction(actions, stageKey(action));
}

/** Лента хода: шаги по порядку, найденные источники и итог; узлы соединены тонкой линией. */
export function LeoStepsTimeline({ message, steps }: { readonly message: LeoMessage; readonly steps: LeoStep[] }) {
  const t = useTranslations("leo");
  const tActions = useTranslations("leoActions");
  const tTools = useTranslations("leoActionsTools");
  const isRunning = message.status === "streaming";
  const sources = message.sources ?? [];
  const groups = useMemo(
    () => groupLabeledSteps(steps, (action, detail, count) => activityLabel(tActions, tTools, action, detail, count)),
    [steps, tActions, tTools],
  );

  return (
    <ol aria-label={t("steps.label")} aria-live="polite" className="mt-3 flex flex-col">
      {groups.map((group) => (
        <StepRow key={group.key} group={group} />
      ))}
      {sources.length > 0 ? (
        <Row mark={<BookOpen className="size-3.5 text-muted-foreground" />}>
          <LeoStepSources sources={sources} />
        </Row>
      ) : null}
      {isRunning ? <IdleRow message={message} steps={steps} /> : null}
    </ol>
  );
}

function Row({ mark, children }: { readonly mark: ReactNode; readonly children: ReactNode }) {
  return (
    <li className="group/row fade-in slide-in-from-bottom-1 relative flex animate-in gap-3 pb-3 duration-300 last:pb-0 motion-reduce:animate-none">
      <span
        aria-hidden="true"
        className="absolute start-[7.5px] top-[19px] -bottom-px w-px bg-border group-last/row:hidden"
      />
      <span aria-hidden="true" className="flex h-5 w-4 shrink-0 items-center justify-center">
        {mark}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">{children}</div>
    </li>
  );
}

/** Узел идущего шага: пульсирующая синяя точка, как на всех лентах работы Leo. */
const ACTIVE_MARK = <span className="size-2 animate-pulse rounded-[2px] bg-blue-500 motion-reduce:animate-none" />;

function StepRow({ group }: { readonly group: StepGroup }) {
  const t = useTranslations("leo");
  const locale = useLocale();
  const action = isLeoActionId(group.action) ? LEO_ACTIONS[group.action] : null;
  const showDuration = group.durationMs !== undefined && group.durationMs >= MIN_VISIBLE_DURATION_MS;
  // Что Leo искал — его собственный текст: в кавычках языка и со своим направлением.
  const meta = group.detail ? t("steps.detail", { detail: group.detail }) : null;

  return (
    <Row mark={<StepMark status={group.status} action={group.action} />}>
      <div className="flex items-baseline justify-between gap-3">
        <span className={cn("text-sm", group.status === "running" ? "shimmer" : "text-muted-foreground")}>
          {group.label}
          {group.count > 1 && (
            <span className="ms-1.5 rounded-sm bg-muted px-1 py-0.5 font-mono text-[10px] text-muted-foreground tabular-nums">
              ×{group.count}
            </span>
          )}
          {action?.access === "approval" && (
            <span className="ms-1.5 rounded-sm bg-muted px-1 py-0.5 text-[10px] uppercase tracking-wide">
              {t("steps.needsApproval")}
            </span>
          )}
        </span>
        {showDuration && (
          <span className="shrink-0 font-mono text-muted-foreground text-xs tabular-nums">
            {formatDuration(locale, group.durationMs ?? 0)}
          </span>
        )}
      </div>
      {meta ? (
        <span dir="auto" className="-mt-1 truncate text-muted-foreground/80 text-xs">
          {meta}
        </span>
      ) : null}
    </Row>
  );
}

function StepMark({ status, action }: { readonly status: LeoStep["status"]; readonly action: string }) {
  if (status === "running") return ACTIVE_MARK;
  if (status === "error") return <X className="size-3.5 text-destructive" />;
  if (status === "stopped") return <Square className="size-2.5 fill-current text-muted-foreground" />;
  const mark = stepMark(action);
  if (mark === "web") return <Globe className="size-3.5 text-muted-foreground" />;
  if (mark === "search") return <Search className="size-3.5 text-muted-foreground" />;
  return <span className="size-1.5 rounded-full bg-muted-foreground/50" />;
}

/** Ход идёт, а шага нет: Leo начинает, думает между шагами или пишет ответ. */
function IdleRow({ message, steps }: { readonly message: LeoMessage; readonly steps: LeoStep[] }) {
  const t = useTranslations("leo");
  const tActions = useTranslations("leoActions");
  if (steps.some((step) => step.status === "running")) return null;
  let label = t("steps.gettingStarted");
  if (message.content.length > 0) label = tActions("write_answer");
  else if (steps.length > 0) label = tActions("think");
  return (
    <Row mark={ACTIVE_MARK}>
      <span className="shimmer text-sm">{label}</span>
    </Row>
  );
}
