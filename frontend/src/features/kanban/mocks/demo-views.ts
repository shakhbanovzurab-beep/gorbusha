import type { BoardDetail } from "../domain/boards-contract";
import type { TaskDetail } from "../domain/tasks-contract";
import { demo } from "./demo-board";
import type { DemoBoard } from "./demo-types";

const now = () => new Date().toISOString();

export function boardDetail(board: DemoBoard): BoardDetail {
  return {
    board: board.summary,
    stickers: [],
    columns: board.columns.map(({ head, cardIds }) => ({
      ...head,
      cards: cardIds.flatMap((id) => (board.cards[id] ? [board.cards[id]] : [])),
    })),
    revision: board.revision,
    server_now: now(),
  };
}

export function taskDetail(board: DemoBoard, taskId: string): TaskDetail | null {
  const item = board.cards[taskId];
  if (!item) return null;
  const owner = board.columns.find((column) => column.cardIds.includes(taskId));
  const state = demo();
  return {
    ...item,
    description: state.descriptions[taskId] ?? "",
    recurrence: null,
    other_values: [],
    source: { kind: "manual", meeting: null, finding: null, chat: null },
    subtasks: state.subtasks[taskId] ?? [],
    attachments: [],
    placement: owner ? { board_id: board.summary.id, column_id: owner.head.id } : null,
    created_at: board.summary.created_at,
    updated_at: now(),
    completed_at: item.status === "done" ? now() : null,
    server_now: now(),
  };
}
