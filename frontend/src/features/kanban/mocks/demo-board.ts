import type { Card } from "../domain/tasks-contract";
import { seedKanban } from "./demo-seed";
import type { DemoBoard, DemoKanban } from "./demo-types";

const shared = globalThis as typeof globalThis & { kanbanBoardsDemo?: DemoKanban };

export function demo(): DemoKanban {
  shared.kanbanBoardsDemo ??= seedKanban();
  return shared.kanbanBoardsDemo;
}

export function findBoard(id: string): DemoBoard | null {
  return demo().boards.find((board) => board.summary.id === id) ?? null;
}

export function findTask(taskId: string): { board: DemoBoard; card: Card } | null {
  for (const board of demo().boards) {
    const card = board.cards[taskId];
    if (card) return { board, card };
  }
  return null;
}

export function touch(board: DemoBoard) {
  board.revision += 1;
  board.summary.task_count = Object.keys(board.cards).length;
}

/** Takes a card out of its column and puts it into `columnId` at `position`. */
export function moveCard(board: DemoBoard, taskId: string, columnId: string, position: number) {
  const item = board.cards[taskId];
  const target = board.columns.find((column) => column.head.id === columnId);
  if (!item || !target) return null;
  for (const column of board.columns) column.cardIds = column.cardIds.filter((id) => id !== taskId);
  target.cardIds.splice(Math.max(0, Math.min(position, target.cardIds.length)), 0, taskId);
  item.status = target.head.kind;
  touch(board);
  return item;
}
