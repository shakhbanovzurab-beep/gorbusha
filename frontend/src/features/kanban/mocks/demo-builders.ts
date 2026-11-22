import type { ColumnHead } from "../domain/boards-contract";
import type { Card, Subtask, TaskStatus } from "../domain/tasks-contract";

const DAY = 86_400_000;

export const day = (offset: number) => new Date(Date.now() + offset * DAY).toISOString().slice(0, 10);
export const at = (offsetHours: number) => new Date(Date.now() + offsetHours * 3_600_000).toISOString();

export type CardExtra = Partial<Omit<Card, "id" | "title" | "status">>;

export function blankCard(id: string, title: string, status: TaskStatus, extra: CardExtra = {}): Card {
  return {
    id,
    title,
    status,
    priority: null,
    starts_on: null,
    due_on: null,
    assignee: null,
    cover: null,
    values: {},
    subtasks_done: 0,
    subtasks_total: 0,
    comment_count: 0,
    attachment_count: 0,
    recurring: false,
    leo_fields: [],
    space: null,
    jira: null,
    source_chat: null,
    can_delete: true,
    stopwatch: null,
    timer: null,
    time_tracking: null,
    ...extra,
  };
}

export function column(id: string, title: string, kind: TaskStatus, color: ColumnHead["color"]): ColumnHead {
  return { id, title, kind, color, collapsed: false };
}

export const subtask = (id: string, title: string, done: boolean): Subtask => ({ id, title, done });
