import type { BoardSummary, ColumnHead } from "../domain/boards-contract";
import type { Card, Comment, Subtask } from "../domain/tasks-contract";

/** One board of the demo, with its columns' card ids kept apart from the cards themselves. */
export interface DemoBoard {
  summary: BoardSummary;
  columns: { head: ColumnHead; cardIds: string[] }[];
  cards: Record<string, Card>;
  revision: number;
}

/** The whole demo state: boards, the incoming counter and the text parts of tasks. */
export interface DemoKanban {
  boards: DemoBoard[];
  incoming: { board_id: string | null; open: number };
  comments: Record<string, Comment[]>;
  descriptions: Record<string, string>;
  subtasks: Record<string, Subtask[]>;
}
