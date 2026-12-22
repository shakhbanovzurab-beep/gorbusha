"use client";

import type { ReactNode } from "react";

import { Kanban as KanbanIcon, List, type LucideIcon, Plus, Table2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

import type { BoardSummary } from "../domain/boards-contract";
import { BoardControls } from "./board-controls";
import { JiraSyncStatus } from "./jira-sync-status";

export type BoardView = "board" | "list" | "table";

const VIEWS: { view: BoardView; icon: LucideIcon }[] = [
  { view: "board", icon: KanbanIcon },
  { view: "list", icon: List },
  { view: "table", icon: Table2 },
];

type KanbanToolbarProps = {
  boards: BoardSummary[];
  current: BoardSummary;
  view: BoardView;
  onViewChange: (view: BoardView) => void;
  /** Добавляет в первую колонку; undefined, пока доску нельзя менять. */
  onAddTask?: () => void;
  /** Поиск и фильтры доски — в той же строке, сразу за выбором вида; их нет, пока доска грузится. */
  filters?: ReactNode;
  /** Действия доски перед «Добавить задачу» (кнопка «Поля»); их нет, пока доска грузится. */
  children?: ReactNode;
};

/**
 * Одна строка над доской: выбор доски и вида, поиск и фильтры, статус синхронизации с Jira, действия доски и
 * «Добавить задачу». Фильтры занимают оставшееся место и листаются вбок, если не помещаются. Кнопок без действия
 * здесь нет.
 */
export function KanbanToolbar({
  boards,
  current,
  view,
  onViewChange,
  onAddTask,
  filters,
  children,
}: KanbanToolbarProps) {
  const t = useTranslations("kanban");
  return (
    <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 py-2 sm:py-3 lg:px-6 xl:flex-nowrap">
      <div className="min-w-0 flex-1 xl:max-w-72 xl:flex-initial">
        {/* Заголовок страницы — имя доски; на экране его показывает переключатель досок. */}
        <h1 className="sr-only">{current.name}</h1>
        <BoardControls boards={boards} current={current} />
      </div>
      {/* Вид и фильтры: до ноутбука — своя строка, которая листается вбок целиком. */}
      <div className="no-scrollbar order-last -mx-4 flex min-w-0 basis-[calc(100%+2rem)] items-center gap-3 overflow-x-auto overscroll-x-contain px-4 xl:order-none xl:mx-0 xl:flex-1 xl:basis-0 xl:overflow-visible xl:px-0">
        <Tabs value={view} onValueChange={(v) => onViewChange(v as BoardView)} className="shrink-0">
          <TabsList aria-label={t("views.label")}>
            {VIEWS.map(({ view: value, icon: Icon }) => (
              <TabsTrigger key={value} value={value} className="gap-2">
                <Icon />
                {t(`views.${value}`)}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        {filters}
        <JiraSyncStatus board={current} />
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {children}
        <Button disabled={!onAddTask} onClick={onAddTask}>
          <Plus data-icon="inline-start" />
          <span className="max-sm:sr-only">{t("addTask")}</span>
        </Button>
      </div>
    </div>
  );
}
